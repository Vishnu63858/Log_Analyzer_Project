import unittest

from main import build_arg_parser


class TestCliDefaults(unittest.TestCase):
    def test_parser_defaults_to_sample_logs_when_log_dir_omitted(self):
        args = build_arg_parser().parse_args([])
        self.assertEqual(args.log_dir, "sample_logs")
        self.assertEqual(args.out_dir, "reports")


if __name__ == "__main__":
    unittest.main()
