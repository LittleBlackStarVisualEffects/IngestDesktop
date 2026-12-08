"""Container tags of movies (ComfyUI prompt / workflow, comment, title...) end up in the item's
metadata, with short {metadata.prompt_text} / {metadata.negative_text}."""
import json
import unittest
from unittest import mock

from logic import metadata

GRAPH = {
    "3": {"class_type": "KSampler", "inputs": {"seed": 1, "positive": ["6", 0], "negative": ["7", 0], "model": ["4", 0]}},
    "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "x.safetensors"}},
    "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "a red fox in snow", "clip": ["4", 1]}},
    "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry", "clip": ["4", 1]}},
}


def probe(format_tags):
    return {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720,
                         "avg_frame_rate": "24/1", "nb_frames": "48", "tags": {"encoder": "Lavc"}}],
            "format": {"duration": "2.0", "tags": format_tags}}


class TestComfyMetadata(unittest.TestCase):
    def read(self, tags):
        with mock.patch.object(metadata, "get_ffprobe_data", return_value=probe(tags)):
            return metadata.get_image_info_metadata("c:/x/clip.mp4", "ffprobe", "")

    def test_container_tags(self):
        md = self.read({"prompt": json.dumps(GRAPH), "workflow": '{"nodes": []}', "title": "Fox",
                        "encoder": "container encoder"})
        self.assertEqual(md["title"], "Fox")
        self.assertIn("KSampler", md["prompt"])
        self.assertEqual(md["workflow"], '{"nodes": []}')
        self.assertEqual(md["encoder"], "Lavc")            # the stream's own value wins
        self.assertEqual(md["prompt_text"], "a red fox in snow")
        self.assertEqual(md["negative_text"], "blurry")
        self.assertEqual(md["width"], 1280)

    def test_comment_json(self):
        md = self.read({"comment": json.dumps({"prompt": json.dumps(GRAPH), "workflow": {}})})
        self.assertEqual(md["prompt_text"], "a red fox in snow")

    def test_no_sampler_and_no_data(self):
        g = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": "just text"}}}
        self.assertEqual(metadata.comfy_prompt_texts({"prompt": json.dumps(g)}), {"prompt_text": "just text"})
        self.assertEqual(metadata.comfy_prompt_texts({"comment": "hello"}), {})
        self.assertEqual(metadata.comfy_prompt_texts({"prompt": "not json"}), {})

    def test_link_chains(self):
        g = dict(GRAPH)
        g["3"] = {"class_type": "KSampler", "inputs": {"positive": ["8", 0], "negative": ["7", 0]}}
        g["8"] = {"class_type": "ConditioningCombine", "inputs": {"c1": ["6", 0], "c2": ["9", 0]}}
        g["9"] = {"class_type": "CLIPTextEncode", "inputs": {"text": "golden hour"}}
        self.assertEqual(metadata.comfy_prompt_texts({"prompt": json.dumps(g)})["prompt_text"],
                         "a red fox in snow | golden hour")


if __name__ == "__main__":
    unittest.main()
