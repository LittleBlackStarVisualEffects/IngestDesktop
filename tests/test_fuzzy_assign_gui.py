"""Guess AYON Folder, Task, Variant: the window, the rules, learning from picks, golden items."""
import sys
import unittest

from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import Qt

app = QApplication.instance() or QApplication(sys.argv)

from gui.fuzzy_assign_dialog import FuzzyAssignDialog, FolderPicker, C_PARTS, C_LABEL, C_FILE, C_SCORE  # noqa: E402
from gui.main_window import MainWindow  # noqa: E402
from logic import guess_assign as ga  # noqa: E402
from logic.items import ImageItem  # noqa: E402

FOLDERS = [
    {"name": "sq010", "type": "Sequence", "path": "/shots/sq010", "tasks": [], "children": []},
    {"name": "sh0010", "type": "Shot", "path": "/shots/sq010/sh0010",
     "tasks": [{"name": "comp", "type": "Compositing", "assignees": ["ann"]}, {"name": "roto", "type": "Roto"}]},
    {"name": "sh0020", "type": "Shot", "path": "/shots/sq010/sh0020",
     "tasks": [{"name": "comp", "type": "Compositing"}]},
    {"name": "edit01_sh030", "type": "Shot", "path": "/shots/edit01/edit01_sh030",
     "tasks": [{"name": "aivid", "type": "Compositing"}]},
    {"name": "edit01_sh040", "type": "Shot", "path": "/shots/edit01/edit01_sh040",
     "tasks": [{"name": "aivid", "type": "Compositing"}]},
]


def _item(name, folder_name=""):
    it = ImageItem(f"D:/FOOTAGE/AI_vids/lgt/{name}.mp4", name, category="Video", camel_case=False)
    if folder_name:
        it.metadata["folder_name"] = folder_name
    return it


class TestWindow(unittest.TestCase):
    def test_one_row_per_item_and_title(self):
        items = [_item("obsdn_SH010_v001"), _item("obsdn_SH010_v002"), _item("whatever")]
        dlg = FuzzyAssignDialog(items, FOLDERS)
        self.assertEqual(dlg.windowTitle(), "Guess AYON Folder, Task, Variant")
        self.assertEqual(dlg.table.rowCount(), 3)
        self.assertIn("/shots/sq010/sh0010", dlg._folder_combos[0].currentText())
        self.assertTrue(all(c.isChecked() for c in dlg._checks))  # opens with every row ticked
        dlg._checks[2].setChecked(False)
        dlg.regenerate()
        self.assertFalse(dlg._checks[2].isChecked())  # guessing again keeps the user's ticks
        self.assertGreater(dlg._folder_combos[2].count(), 1)  # weak guess still offers folders

    def test_label_column_and_sorting(self):
        items = [_item("ccc_x"), _item("aaa_y"), _item("bbb_z")]
        dlg = FuzzyAssignDialog(items, FOLDERS, rule=ga.Rule(folder_source="file"))
        self.assertEqual([dlg.table.item(v, C_LABEL).text() for v in range(3)], ["ccc_x", "aaa_y", "bbb_z"])
        dlg._on_header_clicked(C_LABEL)
        self.assertEqual([dlg.table.item(v, C_LABEL).text() for v in range(3)], ["aaa_y", "bbb_z", "ccc_x"])
        self.assertEqual([dlg.item_index(v) for v in range(3)], [1, 2, 0])
        # the checkbox widget moves with its row
        holder = dlg.table.cellWidget(0, 0)
        self.assertIs(holder.findChild(type(dlg._checks[1])), dlg._checks[1])
        dlg._on_header_clicked(C_LABEL)  # again: descending
        self.assertEqual(dlg.table.item(0, C_LABEL).text(), "ccc_x")
        # texts written after sorting land on the right row, selection maps back to items
        dlg.regenerate()
        self.assertEqual(dlg.table.item(0, C_FILE).text(), "ccc_x.mp4")
        dlg.table.selectRow(0)
        self.assertEqual(dlg.selected_rows(), [0])
        dlg._on_header_clicked(C_SCORE)
        self.assertEqual(sorted(dlg.item_index(v) for v in range(3)), [0, 1, 2])

    def test_parts_rule_and_task_rule(self):
        items = [_item("vendor_edit01_sh040_comp")]
        rule = ga.Rule(folder_source="file", folder_groups="2 3", task_mode="name", task_values="aivid")
        dlg = FuzzyAssignDialog(items, FOLDERS, rule=rule)
        self.assertIn("/shots/edit01/edit01_sh040", dlg._folder_combos[0].currentText())
        self.assertEqual(dlg._task_combos[0].currentData()["name"], "aivid")
        self.assertIn("<2:edit01>", dlg.table.item(0, C_PARTS).text())
        (it, folder, task, variant, by), = dlg.result_assignments()
        self.assertEqual((folder["path"], task["name"], by), ("/shots/edit01/edit01_sh040", "aivid", "guess"))

    def test_hand_pick_learns_and_guesses_the_rest(self):
        a, b = _item("vendorX_edit01_sh030_v1"), _item("vendorX_edit01_sh040_v1")
        dlg = FuzzyAssignDialog([a, b], FOLDERS, rule=ga.Rule(folder_source="path"))  # a bad rule
        dlg._picked[0] = FOLDERS[3]
        dlg.learn_from_picks()
        self.assertNotEqual(dlg.rule.folder_source, "path")
        self.assertIn("/shots/edit01/edit01_sh040", dlg._folder_combos[1].currentText())
        bys = {it.label: by for it, _f, _t, _v, by in dlg.result_assignments()}
        self.assertEqual(bys["vendorX_edit01_sh030_v1"], "user")
        self.assertIn("agrees with 1 of the 1", dlg.lbl_info.text())

    def test_variant_pick_from_task(self):
        products = [{"name": "renderMain", "type": "render", "task_name": "comp"}]
        rule = ga.Rule(variant_mode="pick")
        dlg = FuzzyAssignDialog([_item("sh0010_x")], FOLDERS, rule=rule, products_for=lambda f: products)
        texts = [dlg._variant_combos[0].itemText(i) for i in range(dlg._variant_combos[0].count())]
        self.assertIn("Main", texts)

    def test_folder_picker_lists_folders_with_tasks(self):
        p = FolderPicker(FOLDERS)
        texts = [p.list.item(i).text() for i in range(p.list.count())]
        self.assertNotIn("/shots/sq010", texts)  # no tasks
        p.filter.setText("edit01")
        shown = [p.list.item(i).text() for i in range(p.list.count()) if not p.list.item(i).isHidden()]
        self.assertEqual(shown, ["/shots/edit01/edit01_sh030", "/shots/edit01/edit01_sh040"])


class TestInApp(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()
        self.window.ayon_panel.set_hierarchy(FOLDERS)
        self.window.ayon = type("Connected", (), {"is_connected": True})()
        self.window._parse_item_tags = lambda it: None
        self.window.config["auto_assign_fuzzy"] = "Ask"
        self.logs = []
        self.window.log_message = lambda m, level="info": self.logs.append(m)
        self.shown = []
        self._exec = FuzzyAssignDialog.exec
        test = self

        def fake_exec(dlg):
            test.shown.append(dlg)
            return QDialog.Accepted
        FuzzyAssignDialog.exec = fake_exec

    def tearDown(self):
        FuzzyAssignDialog.exec = self._exec
        self.window.close()

    def test_panel_lists_folders_not_tasks(self):
        paths = sorted(f["path"] for f in self.window.ayon_panel.all_folders())
        self.assertIn("/shots/sq010/sh0010", paths)
        self.assertNotIn("/shots/sq010/sh0010/comp", paths)

    def test_lists_every_item_even_with_the_same_parsed_name(self):
        items = [_item(f"obsdn_sh0{n}0_v1", folder_name="AI_vids") for n in (1, 2)] + [_item("magnific_x")]
        self.window.model.add_items(items)
        self.window.perform_auto_assign(fuzzy=True)
        self.assertEqual(len(self.shown), 1)
        self.assertEqual(self.shown[0].items, items)

    def test_assign_button_exact_only(self):
        self.window.model.add_items([_item("SH010_comp", folder_name="SH010")])
        self.window.perform_auto_assign(fuzzy=False)
        self.assertEqual(self.shown, [])
        self.assertTrue(any("Guess Assign" in m for m in self.logs))

    def test_guess_assigns_ticked_rows_as_guess(self):
        it = _item("obsdn_SH010_v001")
        self.window.model.add_items([it])
        self.window.perform_auto_assign(fuzzy=True)
        self.assertEqual(it.ayon_path, "/shots/sq010/sh0010/comp")
        self.assertEqual(it.ayon_assigned_by, "guess")
        self.assertEqual(self.window.config.get("guess_folder_source"), "label")  # rules remembered

    def test_reviews_follow_their_footage(self):
        main = _item("obsdn_SH010_v001")
        review = ImageItem("D:/FOOTAGE/AI_vids/lgt/obsdn_SH010_v001_r.mp4", "obsdn_SH010_v001_r",
                           category="Video", camel_case=False)
        main.pair_review(review)
        gmain, gmovie = _item("obsdn_SH020_v001"), _item("obsdn_SH020_v001_g")
        gmain.group_key = gmovie.group_key = "grp"
        gmovie.is_review_repre = True
        self.window.model.add_items([main, review, gmain, gmovie])
        for it, k in ((main, "a"), (review, "a2"), (gmain, "grp"), (gmovie, "grp")):
            it.group_key = k
        gmovie.is_review_repre = True

        def tick_all(dlg):
            self.shown.append(dlg)
            dlg._set_all(True)
            return QDialog.Accepted
        FuzzyAssignDialog.exec = tick_all
        self.window.perform_auto_assign(fuzzy=True)
        self.assertEqual(len(self.shown), 1)
        self.assertEqual(self.shown[0].items, [main, gmain])     # reviews are not guessed
        self.assertEqual(review.ayon_path, main.ayon_path)       # paired review inherits
        self.assertTrue(gmain.ayon_path)
        self.assertEqual(gmovie.ayon_path, gmain.ayon_path)      # group review copies

    def test_golden_items_are_not_listed(self):
        gold, other = _item("obsdn_SH010_v001"), _item("obsdn_SH020_v001")
        gold.ayon_path, gold.ayon_assigned_by = "/shots/sq010/sh0020/comp", "user"
        self.window.model.add_items([gold, other])
        self.window.perform_auto_assign(fuzzy=True)
        self.assertEqual(self.shown[0].items, [other])
        self.assertEqual(gold.ayon_path, "/shots/sq010/sh0020/comp")

    def test_selection_scope(self):
        a, b = _item("obsdn_SH010_v001"), _item("obsdn_SH020_v001")
        self.window.model.add_items([a, b])
        self.window.thumb_area.item_to_thumb[b].setSelected(True)
        self.window.perform_auto_assign(fuzzy=True)
        self.assertEqual(self.shown[0].items, [b])

    def test_auto_mode_assigns_clear_winners_first(self):
        self.window.config["auto_assign_fuzzy"] = "Auto + Ask"
        clear, unsure = _item("obsdn_SH020_v001"), _item("magnific_x")
        self.window.model.add_items([clear, unsure])
        self.window.perform_auto_assign(fuzzy=True)
        self.assertEqual(clear.ayon_path, "/shots/sq010/sh0020/comp")
        self.assertEqual(self.shown[0].items, [unsure])

    def test_preset_named_like_project_uses_auto_assign_rules(self):
        self.window.ayon_panel.combo_project.addItem("PROJ")
        self.window.ayon_panel.combo_project.setCurrentText("PROJ")
        self.window.config["active_preset"] = "PROJ_vendor"
        self.window.config.pop("guess_folder_source", None)
        self.window.config["guess_folder_source"] = ""
        self.window.model.add_items([_item("anything", folder_name="edit01_sh030x")])
        self.window.perform_auto_assign(fuzzy=True)
        self.assertEqual(self.shown[0].rule.folder_source, "rules")

    def test_manual_task_assignment_marks_user(self):
        a = _item("x")
        self.window.model.add_items([a])
        self.window.thumb_area.item_to_thumb[a].setSelected(True)
        self.window._on_ayon_task_selected("/shots/sq010/sh0010", "roto", "Roto")
        self.assertEqual(a.ayon_assigned_by, "user")
        a.clear_ayon_assignment()
        self.assertEqual(a.ayon_assigned_by, "")

    def test_guessed_path_is_marked_in_spreadsheet(self):
        from PySide6.QtCore import Qt
        it = _item("obsdn_SH010_v001")
        self.window.model.add_items([it])
        self.window.perform_auto_assign(fuzzy=True)
        idx = self.window.model.index(self.window.model.items.index(it), 14)
        self.assertIn("Guessed", self.window.model.data(idx, Qt.ToolTipRole))
        self.assertEqual(self.window.model.data(idx, Qt.ForegroundRole).name(), "#e6b450")


class TestPathLimitsInWindow(unittest.TestCase):
    def test_only_under_and_skip(self):
        dlg = FuzzyAssignDialog([_item("edit01_sh030_x")], FOLDERS)
        self.assertIn("/shots/edit01/edit01_sh030", dlg._folder_combos[0].currentText())
        dlg.ed_exclude.setText("shots/edit01")
        dlg.regenerate()
        self.assertNotIn("/shots/edit01", dlg._folder_combos[0].currentText())
        dlg.ed_exclude.setText("")
        dlg.ed_include.setText("shots/sq010")
        dlg.regenerate()
        self.assertTrue(dlg._folder_combos[0].currentText().startswith("/shots/sq010/"))
        self.assertIn("under /shots/sq010", dlg.lbl_info.text())
        self.assertEqual(dlg.rule.to_config()["guess_include_path"], "shots/sq010")


class TestWindowExtras(unittest.TestCase):
    def setUp(self):
        self.items = [_item("obsdn_SH010_v001"), _item("obsdn_SH020_v001"), _item("magnific_x")]
        self.dlg = FuzzyAssignDialog(self.items, FOLDERS)

    def test_variant_user_value(self):
        for b in self.dlg.grp_variant.buttons():
            if b.property("key") == "user":
                b.setChecked(True)
        self.dlg.ed_variant_value.setText("plateMain")
        self.dlg.regenerate()
        self.assertEqual(self.dlg._variant_combos[0].currentText(), "plateMain")
        self.assertEqual(self.dlg.rule.to_config()["guess_variant_value"], "plateMain")
        variants = {it.label: v for it, _f, _t, v, _b in self.dlg.result_assignments()}
        self.assertEqual(variants["obsdn_SH010_v001"], "plateMain")

    def test_tick_selected_rows(self):
        self.dlg._set_all(False)
        from PySide6.QtCore import QItemSelectionModel
        sm = self.dlg.table.selectionModel()
        for r in (0, 2):
            sm.select(self.dlg.table.model().index(r, 1), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self.assertEqual(self.dlg.selected_rows(), [0, 2])
        self.dlg.btn_tick_sel.click()
        self.assertEqual([c.isChecked() for c in self.dlg._checks], [True, False, True])
        self.dlg.btn_untick_sel.click()
        self.assertEqual([c.isChecked() for c in self.dlg._checks], [False, False, False])

    def test_variant_parts_field(self):
        d = self.dlg
        self.assertFalse(d.ed_variant_groups.isHidden())   # Parsed (default): Parts shown
        self.assertTrue(d.ed_variant_value.isHidden())
        d.ed_variant_groups.setText("-1")
        d.regenerate()
        self.assertEqual(d._variant_combos[0].currentText(), "v001")  # label obsdn_SH010_v001
        self.assertIn("{3:v001}", d.table.item(0, C_PARTS).text())
        for b in d.grp_variant.buttons():
            if b.property("key") == "user":
                b.setChecked(True)
        self.assertTrue(d.ed_variant_groups.isHidden())
        self.assertFalse(d.ed_variant_value.isHidden())

    def test_rows_are_selectable_by_click(self):
        t = self.dlg.table
        for v in range(t.rowCount()):  # text cells must be selectable or clicking selects nothing
            for c in range(t.columnCount()):
                it = t.item(v, c)
                if it is not None:
                    self.assertTrue(it.flags() & Qt.ItemIsSelectable, (v, c))
        self.assertFalse(t.verticalHeader().isHidden())  # row numbers to click

    def test_rule_fields_line_up_in_one_column(self):
        grid = self.dlg.ed_groups.parentWidget().layout()
        cols = set()
        for ed in (self.dlg.ed_groups, self.dlg.ed_tasks, self.dlg.ed_variant_value):
            self.assertIs(ed.parentWidget().layout(), grid)
            cols.add(grid.getItemPosition(grid.indexOf(ed))[1])
            self.assertEqual(ed.width(), self.dlg.ed_groups.width())
        self.assertEqual(len(cols), 1)
        self.assertEqual((self.dlg.chk_task.text(), self.dlg.chk_variant.text()), ("Task", "Variant"))
