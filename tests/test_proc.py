"""Conversion commands run without cmd.exe unless they use shell syntax."""
import os
import unittest

from logic.proc import needs_shell, command_args


class TestCommandArgs(unittest.TestCase):
    def test_quoted_specials_need_no_shell(self):
        self.assertFalse(needs_shell('ffmpeg -i "shot.%04d & co!.exr" -y "out^.jpg"'))
        self.assertFalse(needs_shell('ffmpeg -vf "scale=if(gte(iw\\,ih)\\,512\\,-4)" -y "o.jpg"'))

    def test_shell_syntax_keeps_shell(self):
        self.assertTrue(needs_shell("ffmpeg -i a.exr out.jpg && echo done"))
        self.assertTrue(needs_shell("tool -i a.exr > log.txt"))
        self.assertTrue(needs_shell("tool -i %TEMP%/a.exr"))
        self.assertEqual(command_args("a | b")[1], True)

    def test_plain_command(self):
        args, shell = command_args('ffmpeg -i "a b.exr" -y out.jpg')
        self.assertFalse(shell)
        if os.name == "nt":
            self.assertEqual(args, 'ffmpeg -i "a b.exr" -y out.jpg')
        else:
            self.assertEqual(args, ["ffmpeg", "-i", "a b.exr", "-y", "out.jpg"])


if __name__ == "__main__":
    unittest.main()
