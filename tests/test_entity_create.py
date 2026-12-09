"""Add Folders / Tasks and entity templates (logic/entity_create.py)."""
import unittest
from unittest import mock

from logic import entity_create as ec


class TestNames(unittest.TestCase):
    def test_sequence(self):
        self.assertEqual(ec.sequence_names("sq020_sh200", "sq020_sh210", 3),
                         ["sq020_sh200", "sq020_sh210", "sq020_sh220"])
        self.assertEqual(ec.sequence_names("sh010", "sh020", 2, prefix="sq020_"), ["sq020_sh010", "sq020_sh020"])
        self.assertEqual(ec.sequence_names("sh0090", "sh0100", 2), ["sh0090", "sh0100"])
        self.assertEqual(ec.sequence_names("sh10a", "sh20a", 2), ["sh10a", "sh20a"])
        for bad in (("sh", "sh020", 2), ("sh010", "sq020", 2), ("sh020", "sh010", 2), ("sh010", "sh020", 0)):
            with self.assertRaises(ValueError):
                ec.sequence_names(*bad)

    def test_name_problem(self):
        self.assertEqual(ec.name_problem("sq020_sh200"), "")
        self.assertTrue(ec.name_problem("bad name"))
        self.assertTrue(ec.name_problem("_ok") == "")
        self.assertTrue(ec.name_problem("x-"))


HIER = [{"id": "f1", "name": "sq020", "path": "/sq020", "type": "Sequence", "tasks": [{"name": "edit", "type": "Edit"}],
         "children": [{"id": "f2", "name": "sh010", "path": "/sq020/sh010", "type": "Shot",
                       "tasks": [{"name": "comp", "type": "Compositing"}], "children": []}]}]
TPL = {"name": "Shot", "scope": "studio",
       "tasks": [{"name": "comp", "type": "Compositing"}, {"name": "lgt", "type": "Lighting"}],
       "folders": [{"name": "plates", "type": "Folder", "tasks": [{"name": "roto", "type": "Roto"}], "folders": []}]}


class TestTemplates(unittest.TestCase):
    def test_from_folder(self):
        t = ec.template_from_folder(HIER[0], "Seq", children_only=True)
        self.assertEqual([x["name"] for x in t["tasks"]], ["edit"])
        self.assertEqual(t["folders"][0]["name"], "sh010")
        t2 = ec.template_from_folder(HIER[0], "Seq", children_only=False)
        self.assertEqual(t2["folders"][0]["folders"][0]["tasks"][0]["name"], "comp")
        self.assertEqual(ec.count_template(t2), (2, 2))

    def test_store_and_scope(self):
        lst = ec.store_template([], TPL)
        with self.assertRaises(ValueError):
            ec.store_template(lst, TPL)
        lst = ec.store_template(lst, dict(TPL, tasks=[]), overwrite=True)
        self.assertEqual(len(lst), 1)
        lst = ec.store_template(lst, dict(TPL, scope="PRJ_A"))
        self.assertEqual(len(ec.templates_for(lst, "PRJ_A")), 2)
        self.assertEqual(len(ec.templates_for(lst, "PRJ_B")), 1)

    def test_plan_merge_and_skip(self):
        existing = ec.existing_from_hierarchy(HIER)
        ops, skipped = ec.plan_template(TPL, "sq020/sh010", existing, "merge")
        self.assertEqual(ops, [("task", "sq020/sh010", "lgt", "Lighting"),
                               ("folder", "sq020/sh010", "plates", "Folder"),
                               ("task", "sq020/sh010/plates", "roto", "Roto")])
        existing["sq020/sh010/plates"] = {"tasks": {"roto"}}
        ops, skipped = ec.plan_template(TPL, "sq020/sh010", existing, "skip")
        self.assertEqual(skipped, ["sq020/sh010/plates"])
        self.assertEqual(ops, [("task", "sq020/sh010", "lgt", "Lighting")])
        ops, _ = ec.plan_template(TPL, "sq020/sh010", ec.existing_from_hierarchy(HIER), "merge", tasks=False)
        self.assertEqual(ops, [("folder", "sq020/sh010", "plates", "Folder")])


class TestBackends(unittest.TestCase):
    def test_ayon_backend_and_run(self):
        api = mock.Mock()
        api.create_folder.side_effect = ["n1", "n2"]
        be = ec.AyonBackend("PRJ", api=api, existing=ec.existing_from_hierarchy(HIER))
        ops = [("folder", "sq020", "sh020", "Shot"), ("task", "sq020/sh020", "comp", "Compositing"),
               ("folder", "", "sq030", "Sequence")]
        created, errors = ec.run_ops(be, ops)
        self.assertEqual(errors, [])
        api.create_folder.assert_any_call("PRJ", "sh020", folder_type="Shot", parent_id="f1")
        api.create_task.assert_called_once_with("PRJ", "comp", "Compositing", "n1")
        api.create_folder.assert_any_call("PRJ", "sq030", folder_type="Sequence", parent_id=None)

    def test_failed_folder_skips_children(self):
        api = mock.Mock()
        api.create_folder.side_effect = RuntimeError("exists")
        be = ec.AyonBackend("PRJ", api=api, existing=ec.existing_from_hierarchy(HIER))
        created, errors = ec.run_ops(be, [("folder", "sq020", "sh020", "Shot"),
                                          ("task", "sq020/sh020", "comp", "Compositing")])
        self.assertEqual(len(errors), 2)
        api.create_task.assert_not_called()

    def test_ftrack_backend(self):
        session = mock.MagicMock()
        project = {"id": "p"}
        seq = {"id": "s"}
        queries = {'Project where name is "PRJ"': project,
                   'TypedContext where name is "sq020" and parent.id is "p"': seq,
                   'Type where name is "Compositing"': {"id": "t"}}
        session.query.side_effect = lambda q: mock.Mock(first=mock.Mock(return_value=queries.get(q)))
        session.types = {"Shot": object, "Sequence": object, "Task": object}
        session.create.side_effect = lambda typ, data: {"id": data["name"], **data}
        be = ec.FtrackBackend(session, "PRJ")
        created, errors = ec.run_ops(be, [("folder", "sq020", "sh020", "Shot"),
                                          ("task", "sq020/sh020", "comp", "Compositing"),
                                          ("folder", "sq020", "x", "Weird")])
        self.assertEqual(created, ["sq020/sh020", "sq020/sh020/comp (task)"])
        self.assertIn("no object type", errors[0])
        session.commit.assert_called_once()
        self.assertEqual(session.create.call_args_list[0][0][0], "Shot")

    def test_ftrack_session_reasons(self):
        self.assertIn("not set up", ec.ftrack_session({})[1])
        with mock.patch.dict("sys.modules", {"ftrack_api": None}):
            self.assertIn("not installed", ec.ftrack_session({"ftrack_url": "u", "ftrack_user": "a", "ftrack_key": "k"})[1])


if __name__ == "__main__":
    unittest.main()
