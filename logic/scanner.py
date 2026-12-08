import os
from logic.settings import value
import time
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from PySide6.QtCore import QThread, Signal
from utils import (get_all_files, generate_thumbnail_image,
                   generate_video_thumbnail, generate_placeholder_thumbnail_image,
                   evaluate_preset, calculate_thumbnail_time)
from logic.image_model import ImageItem
from logic.metadata import get_image_info_metadata
from logic import paths as item_paths
from logic.seqparse import split_name, frame_range_info, format_frame
from logic.tag_parser import parse_item_tags
from logic.pairing import PairIndex, footage_stem, footage_id, strip_suffixes, unpair_key, unpaired_set, VIDEO_EXTS
from logic.proc import popen_command


from logic.scan_core import ScanCore, sequence_key  # noqa: F401 (sequence_key re-exported)


from logic.item_context import review_cmd_template  # noqa: E402

class ImageScanner(ScanCore, QThread):
    """ScanCore (logic/scan_core.py) on a QThread: events are Qt signals and items get
    preview images. `finished(items)` is the scan result, NOT QThread.finished."""
    progress = Signal(int, int)  # current, total
    status_text = Signal(str)
    finished = Signal(list)
    item_updated = Signal(object)
    metadata_done = Signal()
    canceled = Signal()
    log = Signal(str)

    def __init__(self, directory, *args, **kwargs):
        QThread.__init__(self)
        ScanCore.__init__(self, directory, *args, **kwargs)

    def run(self):
        self.scan()

    def _emit(self, name, *args):
        getattr(self, name).emit(*args)

    def _preview(self, path, size):
        return generate_thumbnail_image(path, size)

    def _placeholder(self, size, color):
        return generate_placeholder_thumbnail_image(size, color)


def _kill_process_tree(proc):
    """Kill a conversion process and everything it started (also ffmpeg under cmd.exe)."""
    if proc is None or proc.poll() is not None:
        return
    import subprocess
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=0x08000000)
        else:
            proc.kill()
    except Exception as e:
        print(f"Failed to kill conversion process: {e}")


from logic import conversion_log  # noqa: E402


class ThumbnailConversionWorker(QThread):
    item_updated = Signal(object)
    progress = Signal(int, int)
    status_text = Signal(str)
    finished = Signal()
    log = Signal(str)

    def __init__(self, items, model, config, force=False, timeout=6):
        super().__init__()
        self.items = items
        self.model = model
        self.config = config
        self.force = force
        self.timeout = timeout
        self._is_canceled = False
        self.process = None

    def cancel(self):
        self._is_canceled = True
        if self.process:
            try:
                import os
                import subprocess
                if os.name == 'nt':
                    # Kill the whole process tree (cmd.exe and its children)
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], 
                                   capture_output=True, creationflags=0x08000000)
                else:
                    self.process.kill()
            except Exception as e:
                print(f"Failed to kill conversion process: {e}")

    def run(self):
        import subprocess
        import os
        import time
        
        total = len(self.items)
        print(f"[Timer] Starting thumbnail generation for {total} items...")
        self.log.emit(f"Starting thumbnail generation for {total} items...")
        start_time = time.perf_counter()
        for i, item in enumerate(self.items):
            if self._is_canceled:
                break
                
            self.progress.emit(i + 1, total)
            self.status_text.emit(f"Creating Thumbnails, {i+1} from {total} done")
            
            # Only process Stills, Videos, and Sequences
            if item.category[:4].lower() not in ["stil", "vide", "sequ"]:
                print(f"Skipping conversion for {item.file_path}: category '{item.category}' not in ['Still', 'Video', 'Sequence']")
                continue
                
            p_data = item.preset_data or {}
            if not p_data.get("Convert Thumbnail", True):
                print(f"Skipping conversion for {item.file_path}: 'Convert Thumbnail' is disabled in preset")
                continue

            # the review's vfx-transcode super-preset makes the thumbnail too (preset > Use Super-preset)
            from logic.vfx_transcode import preset_thumbnail_command
            cmd_template = preset_thumbnail_command(p_data, value(self.config, "thumb_format"))
            if not cmd_template and p_data.get("Convert Thumbnail Override", False):
                cmd_template = p_data.get("Convert Thumbnail Command", "")
            
            if not cmd_template:
                if item.category == "Still":
                    cmd_template = value(self.config, "cmd_stills")
                elif item.category == "Video":
                    cmd_template = value(self.config, "cmd_videos")
                else:
                    cmd_template = value(self.config, "cmd_sequences")
                
            if not cmd_template:
                print(f"Skipping conversion for {item.file_path}: no command template found (preset or general)")
                continue
                
            paired = (item.metadata or {}).get("paired_thumbnail")
            if paired and not self.force and os.path.isfile(paired):
                # An existing thumbnail was paired during the scan: use it, don't regenerate
                item.conversion_thumb_path = paired
                from utils import generate_thumbnail_image
                qimage = generate_thumbnail_image(paired, value(self.config, "default_thumb_size"))
                if qimage:
                    item.thumbnail_image = qimage
                self.item_updated.emit(item)
                continue

            try:
                # Expand tokens to get the final command and target path
                cmd = self.model.expand_tokens(cmd_template, item)
                target_path = self.model.expand_tokens("{prefs_thumb_path}", item)
                
                if not cmd or not target_path:
                    continue
                    
                # Skip existing if enabled (and not forced)
                if not self.force and value(self.config, "skip_existing_thumbs") and \
                   os.path.exists(target_path) and os.path.getsize(target_path) > 0:
                    print(f"Skipping thumbnail conversion: {target_path} already exists")
                    item.conversion_thumb_path = target_path
                    
                    # Load the QImage on background thread to prevent UI freeze!
                    from utils import generate_thumbnail_image
                    qimage = generate_thumbnail_image(target_path, value(self.config, "default_thumb_size"))
                    if qimage:
                        item.thumbnail_image = qimage
                        
                    self.item_updated.emit(item)
                    continue
                    
                print(f"Executing conversion: {cmd}")
                self.log.emit(f"Executing conversion: {cmd}")
                
                # Ensure output directory exists
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                
                # Run the conversion command
                creationflags = 0
                if os.name == 'nt':
                    creationflags = 0x08000000 # CREATE_NO_WINDOW
                
                print(f"[Timer] Starting to execute conversion subprocess for {item.label}...")
                self.log.emit(f"Starting to execute conversion subprocess for {item.label}...")
                start_cmd_time = time.perf_counter()
                self.process = popen_command(cmd,
                                             stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE,
                                             text=True, encoding="utf-8", errors="replace",
                                             creationflags=creationflags)
                
                try:
                    # Timeout applies to THIS command only; a slow file does not stop the batch
                    per_cmd = self.timeout if self.timeout and self.timeout > 0 else None
                    stdout, stderr = self.process.communicate(timeout=per_cmd)
                    returncode = self.process.returncode
                except subprocess.TimeoutExpired:
                    _kill_process_tree(self.process)
                    try:
                        self.process.communicate(timeout=5)
                    except Exception:
                        pass
                    stdout, stderr = "", f"Timeout: conversion took more than {self.timeout} seconds (Preferences > Conversions > Timeout)."
                    returncode = -1
                except Exception as e:
                    stdout, stderr = "", str(e)
                    returncode = -1
                finally:
                    _kill_process_tree(self.process)
                    self.process = None
                
                elapsed_cmd = time.perf_counter() - start_cmd_time
                print(f"[Timer] Generating thumbnail for {item.label} took {elapsed_cmd:.4f} seconds.")
                self.log.emit(f"Generating thumbnail for {item.label} took {elapsed_cmd:.4f} seconds.")
                
                # Validation: exit code 0, file exists, and size > 0
                if returncode == 0 and os.path.exists(target_path) and os.path.getsize(target_path) > 0:
                    conversion_log.record(item, "thumbnail", True, command=cmd, returncode=returncode,
                                          output=stderr or stdout, target=target_path)
                    item.conversion_thumb_path = target_path
                    
                    # Load the QImage on background thread to prevent UI freeze!
                    from utils import generate_thumbnail_image
                    qimage = generate_thumbnail_image(target_path, value(self.config, "default_thumb_size"))
                    if qimage:
                        item.thumbnail_image = qimage
                        
                    self.item_updated.emit(item)
                else:
                    err = stderr or stdout or "Unknown error"
                    conversion_log.record(item, "thumbnail", False,
                                          reason="" if returncode != 0 else f"The command finished but did not write {target_path}",
                                          command=cmd, returncode=returncode, output=err, target=target_path)
                    print(f"Conversion failed for {item.file_path}: {err}")
                    self.log.emit(f"Conversion failed for {item.label}: {err}")
                    
            except Exception as e:
                conversion_log.record(item, "thumbnail", False, reason=f"Error: {e}")
                print(f"Error during conversion for {item.file_path}: {e}")
                self.log.emit(f"Error during conversion for {item.label}: {e}")
                
        elapsed = time.perf_counter() - start_time
        print(f"[Timer] Thumbnail generation took {elapsed:.4f} seconds.")
        self.status_text.emit(f"Thumbnail generation took {elapsed:.4f} seconds.")
        self.log.emit(f"[Timer] Thumbnail generation took {elapsed:.4f} seconds.")
        self.finished.emit()

class ReviewConversionWorker(QThread):
    item_updated = Signal(object)
    finished = Signal()
    progress = Signal(int, int) # current, total
    status_text = Signal(str)
    log = Signal(str)

    def __init__(self, items, model, config, force_overwrite=False):
        super().__init__()
        self.items = [it for it in items if it.review_status == "waiting"]
        self.model = model
        self.config = config
        self.force_overwrite = force_overwrite
        self._is_canceled = False
        self._is_paused = False
        self.process = None

    def cancel(self):
        self._is_canceled = True
        self.resume() # Ensure we're not stuck in paused state
        if self.process:
            try:
                import os
                import subprocess
                if os.name == 'nt':
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.process.pid)], 
                                   capture_output=True, creationflags=0x08000000)
                else:
                    self.process.kill()
            except Exception as e:
                print(f"Failed to kill review conversion process: {e}")

    def pause(self):
        self._is_paused = True

    def resume(self):
        self._is_paused = False

    def toggle_pause(self):
        self._is_paused = not self._is_paused
        return self._is_paused

    def run(self):
        import subprocess
        import os
        import time
        
        total = len(self.items)
        for i, item in enumerate(self.items):
            while self._is_paused and not self._is_canceled:
                time.sleep(0.5)

            if self._is_canceled:
                break
            
            p_data = item.preset_data or {}
            cmd_template = p_data.get("Convert Review Command", "")
            
            if not cmd_template:
                item.review_status = "failed"
                conversion_log.record(item, "review", False, reason=(
                    f"The preset '{getattr(item, 'preset_name', '') or '?'}' has no Review Cmd "
                    "(Preferences > category tab > preset > Review Cmd, or pick a Super-preset)."))
                self.item_updated.emit(item)
                continue
                
            try:
                item.review_status = "processing"
                self.item_updated.emit(item)
                self.progress.emit(i + 1, total)
                self.status_text.emit(f"Creating Reviews, {i+1} from {total} done. Currently processing: {item.label}")

                # Expand tokens
                # the output goes to the preset's review location, even when the item already
                # has a review (paired by name / its group's movie): {prefs_review_path} in the
                # command means the conversion target here (logic/item_context.py)
                cmd = self.model.expand_tokens(review_cmd_template(
                    cmd_template, item.preset_data, value(self.config, "thumb_format")), item)
                target_path = self.model.expand_tokens("{review_target_path}", item)
                
                if not cmd or not target_path:
                    item.review_status = "failed"
                    conversion_log.record(item, "review", False, command=cmd or cmd_template, target=target_path or "",
                                          reason="The Review Cmd or the review path came out empty after filling in "
                                                 "the tokens (check Rev. Path / Rev. Suffix and the command).")
                    self.item_updated.emit(item)
                    continue
                    
                # Skip existing if enabled (and not forced)
                if not self.force_overwrite and value(self.config, "skip_existing_reviews") and \
                   os.path.exists(target_path) and os.path.getsize(target_path) > 0:
                    print(f"Skipping review conversion: {target_path} already exists")
                    item.review_status = "done"
                    conversion_log.record(item, "review", True, command=cmd, target=target_path,
                                          reason="Skipped - the review already existed (Skip Existing Reviews).")
                    self.item_updated.emit(item)
                    continue
                    
                print(f"Executing review conversion: {cmd}")
                self.log.emit(f"Executing review conversion: {cmd}")
                
                # Ensure output directory exists
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                
                # Run the conversion command
                creationflags = 0
                if os.name == 'nt':
                    creationflags = 0x08000000 # CREATE_NO_WINDOW
                
                # stdout is not read -> DEVNULL (a full stdout pipe would deadlock the tool);
                # stdin closed so a tool can never wait for a "[y/N]" answer.
                self.process = popen_command(cmd,
                                             stdout=subprocess.DEVNULL,
                                             stderr=subprocess.PIPE,
                                             text=True, encoding="utf-8", errors="replace",
                                             creationflags=creationflags)
                
                tail_lines = []
                try:
                    import re
                    # Regex for ffmpeg time output: time=00:00:04.00
                    time_regex = re.compile(r"time=(\d+:\d+:\d+\.\d+)")
                    frame_regex = re.compile(r"frame=\s*(\d+)")
                    try:
                        duration = float(item.metadata.get("duration", 0) or 0)
                    except (TypeError, ValueError):
                        duration = 0.0
                    try:
                        nb_frames = int(item.metadata.get("nb_frames", 0) or 0)
                    except (TypeError, ValueError):
                        nb_frames = 0
                    last_pct = -1
                    
                    # Read stderr line by line for progress
                    # We use readline() because ffmpeg outputs progress updates on stderr
                    while True:
                        line = self.process.stderr.readline()
                        if not line and self.process.poll() is not None:
                            break
                        
                        if not line:
                            continue
                        tail_lines.append(line.rstrip())
                        if len(tail_lines) > 40:
                            tail_lines.pop(0)

                        # Sequences have no duration: use the frame counter instead
                        f_match = frame_regex.search(line)
                        if f_match and duration <= 0 and nb_frames > 1:
                            pct = min(100, int(int(f_match.group(1)) * 100 / nb_frames))
                            if pct // 10 > last_pct // 10:
                                last_pct = pct
                                item.review_status = f"processing {pct}%"
                                self.item_updated.emit(item)

                        # Parse time
                        match = time_regex.search(line)
                        if match and duration > 0:
                            t_str = match.group(1)
                            # Convert HH:MM:SS.ms to seconds
                            parts = t_str.split(':')
                            if len(parts) == 3:
                                h, m, s = map(float, parts)
                                current_secs = h * 3600 + m * 60 + s
                                pct = int((current_secs / duration) * 100)
                                pct = min(100, max(0, pct))
                                
                                # Only update every 10% to avoid flickering/perf issues
                                if pct // 10 > last_pct // 10:
                                    last_pct = pct
                                    item.review_status = f"processing {pct}%"
                                    self.item_updated.emit(item)
                    
                    returncode = self.process.wait()
                    stdout, stderr = "", "\n".join(tail_lines)
                except Exception as e:
                    stdout, stderr = "", str(e)
                    returncode = -1
                finally:
                    _kill_process_tree(self.process)
                    self.process = None
                
                if returncode == 0 and os.path.exists(target_path) and os.path.getsize(target_path) > 0:
                    item.review_status = "done"
                    conversion_log.record(item, "review", True, command=cmd, returncode=returncode,
                                          output=stderr, target=target_path)
                else:
                    item.review_status = "failed"
                    err = stderr or stdout or "Unknown error"
                    conversion_log.record(item, "review", False,
                                          reason="" if returncode != 0 else f"The command finished but did not write {target_path}",
                                          command=cmd, returncode=returncode, output=err, target=target_path)
                    print(f"Review conversion failed for {item.file_path}: {err}")
                    self.log.emit(f"Review conversion failed for {item.label}: {err}")
                
                self.item_updated.emit(item)
                
            except Exception as e:
                item.review_status = "failed"
                conversion_log.record(item, "review", False, reason=f"Error: {e}")
                self.item_updated.emit(item)
                print(f"Error during review conversion for {item.file_path}: {e}")
                self.log.emit(f"Error during review conversion for {item.label}: {e}")
                
        self.finished.emit()
