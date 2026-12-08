import os
import subprocess
import json
import logging

from logic.proc import resolve_tool, run_tool

IMAGE_EXTENSIONS = {
    ".exr", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".tga", ".dpx", ".hdr"
}

def get_ffprobe_data(path_to_file, ffprobe_exe, logger=None, timeout=6.0):
    """Get metadata via ffprobe."""
    if timeout == 0 or timeout == 0.0:
        timeout = None

    if logger is None:
        logger = logging.getLogger(__name__)

    ffprobe_exe = resolve_tool(ffprobe_exe)
    if not ffprobe_exe:
        logger.warning("FFprobe not found (check Preferences > Conversions > ffprobe path)")
        return {}

    args = [
        ffprobe_exe,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        path_to_file
    ]

    try:
        result = run_tool(args, timeout=timeout)
        return json.loads(result.stdout)
    except Exception as e:
        logger.error(f"Failed to get ffprobe data for {path_to_file}: {e}")
        return {}

def get_oiio_info_for_input(path_to_file, oiiotool_exe, logger=None, timeout=6.0):
    """Get metadata via oiiotool."""
    if timeout == 0 or timeout == 0.0:
        timeout = None

    if logger is None:
        logger = logging.getLogger(__name__)

    oiiotool_exe = resolve_tool(oiiotool_exe)
    if not oiiotool_exe:
        logger.warning("OIIOTool not found (check Preferences > Conversions > oiiotool path)")
        return {}

    # oiiotool doesn't have a direct JSON output for info in older versions
    # but we can parse the verbose output or use specific formatting if available.
    # For now, let's try a simple approach or look for --info:format json
    
    args = [
        oiiotool_exe,
        "--info:format=xml", "-v",
        path_to_file
    ]

    try:
        result = run_tool(args, timeout=timeout)
        import xml.etree.ElementTree as ET
        root = ET.fromstring(oiio_xml_text(result.stdout))
        
        output = {"attribs": {}}
        # The XML usually has ImageSpec as the root or under a top-level element
        # We'll look for common tags
        spec = root.find(".//ImageSpec")
        if spec is None:
            spec = root # Try root if ImageSpec not found
            
        for child in spec:
            if child.tag == "attrib":
                name = child.get("name")
                if name:
                    val = child.text
                    if "smpte:" in name.lower():
                        name = name.split(":", 1)[-1]
                    output["attribs"][name] = val
                    output[name.lower()] = val
            else:
                output[child.tag.lower()] = child.text
        use_display_window(output)
        return output
    except Exception as e:
        logger.error(f"Failed to get OIIO info for {path_to_file}: {e}")
        return {}

def oiio_xml_text(stdout):
    """The XML part of `oiiotool --info:format=xml -v` output. With -v oiiotool first
    prints "Reading <file>", which is not XML; everything before the first
    <ImageSpec> is dropped. Several subimages give several <ImageSpec> elements,
    so they are wrapped in one root."""
    text = stdout or ""
    start = text.find("<ImageSpec")
    if start < 0:
        return text
    return "<oiio>" + text[start:] + "</oiio>"


def use_display_window(info):
    """width/height = the display (full) window, like ffprobe and AYON expect. oiiotool's
    width/height are the data window, which is larger with overscan; it is kept as
    data_width/data_height (and data_x/data_y for its origin)."""
    for key in ("width", "height", "x", "y"):
        if key in info:
            info["data_" + key] = info[key]
    for key in ("width", "height"):
        full = info.get("full_" + key)
        try:
            if full is not None and int(full) > 0:
                info[key] = full
        except (TypeError, ValueError):
            pass
    return info


def is_oiio_supported(oiiotool_exe):
    return oiiotool_exe and os.path.exists(oiiotool_exe)

def parse_rate(value):
    """'24000/1001' -> 23.976..., '25' -> 25.0, '0/0' or junk -> None."""
    if value is None:
        return None
    s = str(value).strip()
    try:
        if "/" in s:
            num, den = s.split("/", 1)
            num, den = float(num), float(den)
            return num / den if den else None
        v = float(s)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def timecode_to_frames(tc, fps):
    """SMPTE timecode -> frame number.

    Uses the nominal (rounded) rate, as timecode does: 01:00:00:00 @ 23.976 = 86400.
    A ';' or '.' before the frames field marks drop-frame (29.97 / 59.94).
    """
    tc = str(tc).strip()
    drop = ";" in tc or tc.count(".") == 1 and ":" in tc
    parts = tc.replace(";", ":").replace(".", ":").split(":")
    if len(parts) != 4:
        return None
    h, m, s, f = (int(p) for p in parts)
    nominal = int(round(float(fps)))
    if nominal <= 0:
        return None
    total = ((h * 3600) + (m * 60) + s) * nominal + f
    if drop and nominal in (30, 60):
        drop_frames = 2 if nominal == 30 else 4
        total_minutes = h * 60 + m
        total -= drop_frames * (total_minutes - total_minutes // 10)
    return total


def _json(value):
    if isinstance(value, dict):
        return value
    if not isinstance(value, str) or not value.strip().startswith("{"):
        return None
    try:
        data = json.loads(value)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def comfy_prompt_texts(metadata):
    """{"prompt_text": ..., "negative_text": ...} from ComfyUI generation data in the
    metadata: the "prompt" tag (API graph: node id -> {class_type, inputs}), or a "comment"
    tag holding {"prompt": ...} (some save nodes). The positive / negative texts are found
    by following a sampler's positive / negative inputs back to a text input; without a
    sampler, every text-encode node's text counts as positive. {} when there is none."""
    md = metadata or {}
    graph = _json(md.get("prompt"))
    if graph is None:
        outer = _json(md.get("comment"))
        if outer is not None:
            graph = _json(outer.get("prompt")) or (outer if _looks_like_graph(outer) else None)
    if not graph or not _looks_like_graph(graph):
        return {}

    def texts_from(ref, depth=0, seen=None):
        """Strings reached from an input link [node_id, output]."""
        seen = seen if seen is not None else set()
        if depth > 8 or not isinstance(ref, list) or not ref:
            return []
        nid = str(ref[0])
        node = graph.get(nid)
        if nid in seen or not isinstance(node, dict):
            return []
        seen.add(nid)
        inputs = node.get("inputs") or {}
        own = [v for k, v in inputs.items() if isinstance(v, str) and v.strip()
               and k.lower() in ("text", "prompt", "text_g", "text_l", "positive", "negative", "string")]
        if own:
            return own
        out = []
        for v in inputs.values():
            out += texts_from(v, depth + 1, seen)
        return out

    pos, neg = [], []
    for node in graph.values():
        inputs = (node or {}).get("inputs") or {} if isinstance(node, dict) else {}
        if "positive" in inputs or "negative" in inputs:
            pos += texts_from(inputs.get("positive"))
            neg += texts_from(inputs.get("negative"))
    if not pos and not neg:
        for node in graph.values():
            if isinstance(node, dict) and "textencode" in str(node.get("class_type", "")).lower():
                t = (node.get("inputs") or {}).get("text")
                if isinstance(t, str) and t.strip():
                    pos.append(t)
    out = {}
    uniq = lambda xs: " | ".join(dict.fromkeys(x.strip() for x in xs if x.strip()))
    if pos:
        out["prompt_text"] = uniq(pos)
    if neg:
        out["negative_text"] = uniq(neg)
    return out


def _looks_like_graph(d):
    return isinstance(d, dict) and any(isinstance(v, dict) and "inputs" in v for v in d.values())


def frame_count(metadata):
    """The number of frames in `metadata` (nb_frames), or None when it is missing or not a
    positive number ("N/A", "0"...)."""
    try:
        n = int(float((metadata or {}).get("nb_frames")))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def video_frame_end(item, frame_start):
    """Last frame of a movie that starts at frame_start: start + frame count - 1 (the count
    from nb_frames, or duration x frame rate); frame_start when the length is not known."""
    md = getattr(item, "metadata", None) or {}
    n = frame_count(md)
    if n is None:
        rate = parse_rate(md.get("framerate") or md.get("avg_frame_rate") or md.get("r_frame_rate"))
        try:
            dur = float(md.get("duration"))
        except (TypeError, ValueError):
            dur = None
        if rate and dur and dur > 0:
            n = int(round(dur * rate))
    try:
        start = int(frame_start)
    except (TypeError, ValueError):
        return frame_start
    return start + n - 1 if n else start


def get_image_info_metadata(path_to_file, ffprobe_exe, oiiotool_exe, keys=None, logger=None, timeout=6.0):
    """Get flattened metadata from image file.
    
    Based on ayon-core implementation.
    """
    if timeout == 0 or timeout == 0.0:
        timeout = None

    if logger is None:
        logger = logging.getLogger(__name__)

    def _ffprobe_metadata_conversion(metadata):
        output = {}
        if not metadata: return output
        for key, val in metadata.items():
            k_low = key.lower()
            if k_low in ("tags", "disposition") and isinstance(val, dict):
                for sub_k, sub_v in val.items():
                    output[sub_k.lower()] = sub_v
            else:
                output[k_low] = val
        return output

    def _get_video_metadata_from_ffprobe(ffprobe_stream):
        video_stream = None
        for stream in ffprobe_stream.get("streams", []):
            if stream.get("codec_type") == "video":
                video_stream = stream
                break
        out = _ffprobe_metadata_conversion(video_stream)
        # MOV/MXF often keep the timecode in a tmcd/data stream or the container tags
        if "timecode" not in out:
            for stream in ffprobe_stream.get("streams", []):
                tc = (stream.get("tags") or {}).get("timecode")
                if tc:
                    out["timecode"] = tc
                    break
        if "timecode" not in out:
            tc = ((ffprobe_stream.get("format") or {}).get("tags") or {}).get("timecode")
            if tc:
                out["timecode"] = tc
        fmt_dur = (ffprobe_stream.get("format") or {}).get("duration")
        if "duration" not in out and fmt_dur:
            out["duration"] = fmt_dur
        # container tags (title, comment, encoder, and what ComfyUI writes: prompt, workflow);
        # the video stream's own values win
        for k, v in (((ffprobe_stream.get("format") or {}).get("tags")) or {}).items():
            key = str(k).lower()
            if key not in out:
                out[key] = v
        return out

    metadata_stream = None
    ext = os.path.splitext(path_to_file)[-1].lower()
    
    # Try OIIO first for supported images
    if ext in IMAGE_EXTENSIONS and is_oiio_supported(oiiotool_exe):
        oiio_stream = get_oiio_info_for_input(path_to_file, oiiotool_exe, logger=logger, timeout=timeout)
        if "attribs" in (oiio_stream or {}):
            metadata_stream = {}
            for key, val in oiio_stream["attribs"].items():
                if "smpte:" in key.lower():
                    key = key.replace("smpte:", "")
                metadata_stream[key.lower()] = val
            for key, val in oiio_stream.items():
                if key == "attribs":
                    continue
                metadata_stream[key] = val
    
    # Fallback to FFprobe if OIIO failed or extension not supported
    if not metadata_stream:
        ffprobe_stream = get_ffprobe_data(path_to_file, ffprobe_exe, logger, timeout=timeout)
        if "streams" in ffprobe_stream and len(ffprobe_stream["streams"]) > 0:
            metadata_stream = _get_video_metadata_from_ffprobe(ffprobe_stream)

    if not metadata_stream:
        logger.warning(f"Failed to get metadata from file: {path_to_file}")
        return {}

    # ComfyUI generation data: short prompt texts next to the full JSON
    metadata_stream.update(comfy_prompt_texts(metadata_stream))

    # Extract framerate
    # avg_frame_rate is the real rate; r_frame_rate can be a field/timebase rate
    for rate_key in ("avg_frame_rate", "r_frame_rate", "framespersecond"):
        rate = parse_rate(metadata_stream.get(rate_key))
        if rate:
            metadata_stream["framerate"] = rate
            break

    # Ensure width and height are integers
    for key in ["width", "height"]:
        if key in metadata_stream:
            try:
                metadata_stream[key] = int(metadata_stream[key])
            except (TypeError, ValueError):
                pass

    # Calculate start_from_tc if possible
    if "timecode" in metadata_stream and "framerate" in metadata_stream:
        tc = str(metadata_stream["timecode"])
        try:
            start_frame = timecode_to_frames(tc, metadata_stream["framerate"])
            if start_frame is not None:
                metadata_stream["start_from_tc"] = start_frame
        except (TypeError, ValueError) as e:
            logger.warning(f"Cannot read timecode '{tc}': {e}")

    # Calculate nb_frames (total frame count) if missing - or unusable ("N/A", 0: some
    # mov / mxf containers) - but duration/fps exist
    if frame_count(metadata_stream) is None:
        metadata_stream.pop("nb_frames", None)
        if "duration" in metadata_stream and "framerate" in metadata_stream:
            try:
                dur = float(metadata_stream["duration"])
                fps = float(metadata_stream["framerate"])
                # Rounding or int() is usually correct for CFR
                metadata_stream["nb_frames"] = int(round(dur * fps))
            except Exception:
                pass

    if keys is None:
        return metadata_stream

    output = {}
    for key in keys:
        if key in metadata_stream:
            output[key] = metadata_stream[key]
    
    return output
