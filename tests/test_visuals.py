import unittest

try:
    from ytpipe.stages.visuals import layout_items, render_scene
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

# Scene 8 of video 1: five snippets of one file, the tallest slide so far.
TEMPLATE_SCENE = {
    "id": 8, "heading": "Starter template: CLAUDE.md or AGENTS.md",
    "on_screen": ["# Project\nOne-line purpose.", "## Commands\n- test: <your command>\n- lint: <your command>",
                  "## Conventions\n- Errors: <pattern>",
                  "## Boundaries\n- Never edit /generated\n- Ask before adding dependencies",
                  "## Done\n- Tests pass, lint clean"],
}


@unittest.skipUnless(HAVE_PIL, "needs Pillow")
class Slides(unittest.TestCase):
    def test_multiline_items_become_one_code_panel(self):
        blocks = layout_items(["Intro", "a\nb", "c\nd", "Outro", "e\nf"])
        self.assertEqual(blocks, [("bullet", "Intro"), ("code", ["a", "b", "c", "d"]),
                                  ("bullet", "Outro"), ("code", ["e", "f"])])

    def test_plain_bullets_unchanged(self):
        self.assertEqual(layout_items(["one", "two"]), [("bullet", "one"), ("bullet", "two")])

    def test_tall_code_slide_fits(self):
        img, bottom = render_scene(TEMPLATE_SCENE, 1920, 1080)
        self.assertEqual(img.size, (1920, 1080))
        self.assertLessEqual(bottom, 1080)

    def test_huge_snippet_still_fits(self):
        scene = {"id": 1, "heading": "Long", "on_screen": ["\n".join(f"line {i}" for i in range(40)), "after"]}
        _, bottom = render_scene(scene, 1920, 1080)
        self.assertLessEqual(bottom, 1080)  # trimmed with an ellipsis instead of overflowing


if __name__ == "__main__":
    unittest.main()
