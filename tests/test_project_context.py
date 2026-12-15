import unittest
from classes.project_context import ProjectContext, slugify


class ProjectContextTests(unittest.TestCase):
    def test_explicit_name(self):
        ctx = ProjectContext.from_input("/tmp/object/com_table.xlsx", "DC Moscow / POD4")
        self.assertEqual(ctx.name, "DC Moscow / POD4")
        self.assertEqual(ctx.key, "dc-moscow-pod4")

    def test_slug(self):
        self.assertEqual(slugify("Project 01"), "project-01")


if __name__ == "__main__":
    unittest.main()
