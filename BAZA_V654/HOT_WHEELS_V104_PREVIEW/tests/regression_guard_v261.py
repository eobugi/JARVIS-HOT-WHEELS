"""Reject inconsistent discovery and unsafe output before creating files."""
import unittest
from pathlib import Path

def checked_suite(name, expected):
    loader=unittest.TestLoader()
    suite=loader.loadTestsFromName(name)
    discovered=suite.countTestCases()
    if loader.errors or discovered != expected:
        raise ValueError('test discovery does not match reviewed inventory')
    return suite, discovered

def output_dir(path, root, timeout):
    if type(timeout) is not int or not 1 <= timeout <= 600:
        raise ValueError('invalid timeout')
    p=Path(path).absolute()
    if p.is_symlink():
        raise ValueError('symlink output')
    p=p.resolve() # macOS /var and /tmp are system aliases
    # Full handoff root (contains app and documentation).
    if p.is_relative_to(Path(root).resolve().parent):
        raise ValueError('output inside release')
    return p
