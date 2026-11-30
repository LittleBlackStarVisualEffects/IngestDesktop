"""Deadline submission helpers: only paths get backslashes; job / plugin files."""
import unittest

from logic import deadline


class TestDeadline(unittest.TestCase):
    def test_windows_paths_leave_other_slashes(self):
        cmd = ('C:/tools/ffmpeg.exe -r 24000/1001 -i "D:/shots/sh010/a.%04d.exr" '
               '-vf "scale=iw/2:-2" -y "//server/share/out/a_review.mp4"')
        out = deadline.windows_paths(cmd)
        self.assertIn(r"C:\tools\ffmpeg.exe", out)
        self.assertIn("-r 24000/1001", out)
        self.assertIn(r'"D:\shots\sh010\a.%04d.exr"', out)
        self.assertIn('"scale=iw/2:-2"', out)
        self.assertIn(r'"\\server\share\out\a_review.mp4"', out)

    def test_split_command(self):
        self.assertEqual(deadline.split_command('"C:\\Program Files\\x.exe" -i "a b.exr"'),
                         ("C:\\Program Files\\x.exe", '-i "a b.exr"'))
        self.assertEqual(deadline.split_command("ffmpeg -y"), ("ffmpeg", "-y"))
        self.assertEqual(deadline.split_command(""), ("", ""))

    def test_job_info(self):
        info = deadline.job_info("Encoding x", {"deadline_pool": "farm", "deadline_priority": "70"})
        self.assertIn("Name=Encoding x", info)
        self.assertIn("Pool=farm", info)
        self.assertIn("Priority=70", info)
        self.assertEqual(deadline.plugin_info("a.exe", "-x")[2], "Executable=a.exe")


if __name__ == "__main__":
    unittest.main()
