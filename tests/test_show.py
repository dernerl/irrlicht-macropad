"""show() of code.py, against a group that is as strict as CircuitPython's."""

import ast
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent / "firmware" / "code.py"


class StrictGroup(list):
    def __setitem__(self, index, layer):
        if any(layer is item for item in self):
            raise ValueError("Layer already in a group")
        super().__setitem__(index, layer)


def load_show(**names):
    tree = ast.parse(CODE.read_text(encoding="utf-8"))
    function = next(node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "show")
    scope = dict(names)
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(CODE), "exec"), scope)
    return scope


class ShowTests(unittest.TestCase):
    def setUp(self):
        self.home, self.usage, self.timer = object(), object(), object()
        self.splash = StrictGroup([self.home, "timer indicator"])
        self.scope = load_show(splash=self.splash, mascot_group=self.home, PAGES=("usage", "timer"),
                               page_groups={"usage": self.usage, "timer": self.timer}, page=0,
                               current_screen="mascot")

    def test_same_screen_again(self):
        # A question covers the page; leaving it shows the page that is already there.
        for screen, group in (("mascot", self.home), ("page", self.usage), ("page", self.usage)):
            self.scope["show"](screen)
            self.assertIs(self.splash[0], group)
            self.assertEqual(self.scope["current_screen"], screen)

    def test_changing_page(self):
        self.scope["show"]("page")
        self.scope["page"] = 1
        self.scope["show"]("page")
        self.assertIs(self.splash[0], self.timer)


if __name__ == "__main__":
    unittest.main()
