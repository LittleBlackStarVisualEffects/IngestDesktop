"""oiiotool --info:format=xml -v output: the 'Reading ...' line before the XML must not
break parsing, and width/height are the display window (overscan EXR)."""
import unittest
from unittest import mock

from logic import metadata

OUT = """Reading D:\\shots\\utilities.1100.exr
<ImageSpec version="26">
<x>-46</x>
<y>-26</y>
<width>4701</width>
<height>2643</height>
<full_x>0</full_x>
<full_y>0</full_y>
<full_width>4608</full_width>
<full_height>2592</full_height>
<nchannels>7</nchannels>
<attrib name="compression" type="string">zips</attrib>
<attrib name="smpte:TimeCode" type="timecode">01:00:00:00</attrib>
<attrib name="FramesPerSecond" type="rational">24/1</attrib>
</ImageSpec>
"""


class TestOiioXml(unittest.TestCase):
    def _info(self, stdout):
        res = mock.Mock(stdout=stdout)
        with mock.patch.object(metadata, "resolve_tool", lambda exe: exe), \
                mock.patch.object(metadata, "run_tool", return_value=res):
            return metadata.get_oiio_info_for_input("x.exr", "oiiotool.exe")

    def test_reading_line_is_skipped(self):
        info = self._info(OUT)
        self.assertEqual(info["compression"], "zips")
        self.assertEqual(info["nchannels"], "7")

    def test_display_window_is_the_size(self):
        info = self._info(OUT)
        self.assertEqual((info["width"], info["height"]), ("4608", "2592"))
        self.assertEqual((info["data_width"], info["data_height"]), ("4701", "2643"))
        self.assertEqual((info["data_x"], info["data_y"]), ("-46", "-26"))

    def test_full_metadata_uses_oiio(self):
        res = mock.Mock(stdout=OUT)
        with mock.patch.object(metadata, "resolve_tool", lambda exe: exe), \
                mock.patch.object(metadata, "is_oiio_supported", lambda exe: True), \
                mock.patch.object(metadata, "run_tool", return_value=res), \
                mock.patch.object(metadata, "get_ffprobe_data") as ff:
            md = metadata.get_image_info_metadata("x.exr", "ffprobe.exe", "oiiotool.exe")
        ff.assert_not_called()
        self.assertEqual((md["width"], md["height"]), (4608, 2592))
        self.assertEqual(md["framerate"], 24.0)
        self.assertEqual(md["start_from_tc"], 86400)

    def test_several_subimages(self):
        two = OUT + OUT.split("\n", 1)[1]
        self.assertEqual(self._info(two)["width"], "4608")

    def test_no_xml(self):
        self.assertEqual(self._info("Reading x\nerror"), {})


if __name__ == "__main__":
    unittest.main()
