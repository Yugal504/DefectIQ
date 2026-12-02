import csv
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.table import Table
from openpyxl.worksheet.formula import ArrayFormula

import main as orchestrator
from app import main as dashboard
from app.data_loader import load_workbook_data
from app.reconciliation import reconcile
from extraction.data_load import _save_sync_workbook, _sync_issue_statuses, _upsert_rows, data_load_service
from extraction import smartsheet_export, smartsheet_login


class DataSyncTests(unittest.TestCase):
    def setUp(self):
        dashboard._sync_status.update(status="idle", message="")
        self.store = Mock()
        self.store.settings.workbook_path = Path("data/Cockpit_Issue_Tracker.xlsm")

    def tearDown(self):
        dashboard._sync_status.update(status="idle", message="")

    def test_success_targets_dashboard_workbook_and_refreshes(self):
        def run(*args, **kwargs):
            self.assertEqual(kwargs["env"]["MASTER_EXCEL_PATH"], str(self.store.settings.workbook_path.resolve()))
            self.assertFalse(dashboard.excel_writeback.WORKBOOK_LOCK.acquire(blocking=False))
            return SimpleNamespace(returncode=0)

        with patch.object(dashboard.subprocess, "run", side_effect=run):
            dashboard._run_data_sync(self.store)
        self.store.refresh.assert_called_once()
        self.assertEqual(dashboard.data_sync_status({})["status"], "completed")

    def test_failure_does_not_refresh(self):
        with patch.object(dashboard.subprocess, "run", return_value=SimpleNamespace(returncode=22)):
            dashboard._run_data_sync(self.store)
        self.store.refresh.assert_not_called()
        self.assertEqual(dashboard.data_sync_status({})["status"], "failed")
        self.assertIn("Smartsheet export failed", dashboard.data_sync_status({})["message"])

    def test_upsert_clears_old_values(self):
        sheet = Workbook().active
        sheet.append(["IssueID", "Title", "Status"])
        sheet.append([1, "Old", "OPEN"])
        _upsert_rows(sheet, ["IssueID", "Title", "Status"], [["1", "New", ""]], "GitHub", lambda value: value or None, "IssueID")
        self.assertEqual(sheet.cell(2, 2).value, "New")
        self.assertIsNone(sheet.cell(2, 3).value)

    def test_sync_load_uses_exported_file_paths(self):
        cfg = {"sync_only": True, "github_file": Path("latest.csv"), "smartsheet_file": Path("latest.xlsx")}
        with patch.object(orchestrator, "data_load_service", return_value=True) as load:
            self.assertTrue(orchestrator.data_load(cfg))
        load.assert_called_once_with(require_both=True, github_file=cfg["github_file"], smartsheet_file=cfg["smartsheet_file"])

    def test_smartsheet_waits_through_sso_redirect(self):
        urls = ["https://sso.example.com/authorize", "https://app.smartsheet.com/login", "https://app.smartsheet.com/home"]
        with patch.object(smartsheet_login, "_eval_value", side_effect=urls), patch.object(smartsheet_login.time, "sleep"):
            self.assertEqual(smartsheet_login._wait_for_login(Mock(), 5), urls[-1])

    def test_smartsheet_login_timeout_is_a_failure(self):
        with patch.object(smartsheet_login.time, "monotonic", side_effect=[0, 6]):
            self.assertEqual(smartsheet_login._wait_for_login(Mock(), 5), "LOGIN_FAILED")

    def test_smartsheet_export_opens_submenu_by_hover(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "latest.xlsx").touch()
            client = Mock()
            file_center = {"x": 1, "y": 1}
            export_center = {"x": 2, "y": 2}
            excel_center = {"x": 3, "y": 3}
            def center(_client, label, *args, **kwargs):
                return {"File": file_center, "Export": export_center, "Export to Microsoft Excel": excel_center}[label]
            with patch.dict(os.environ, {"SERVICE_TYPE": "org", "SMARTSHEET_SHEET_URL": "https://app.smartsheet.com/sheets/test"}), \
                 patch.object(smartsheet_export, "load_dotenv"), patch.object(smartsheet_export.time, "sleep"), \
                 patch.object(smartsheet_export, "_ev", return_value="https://app.smartsheet.com/sheets/test"), \
                 patch.object(smartsheet_export, "_wait_for_menuitem", side_effect=center), \
                 patch.object(smartsheet_export, "_menuitem_center", side_effect=center), \
                 patch.object(smartsheet_export, "_mouse_move") as move, \
                 patch.object(smartsheet_export, "_mouse_click") as click, \
                 patch.object(smartsheet_export, "_wait_for_download", return_value=folder / "latest.xlsx"):
                self.assertEqual(smartsheet_export.smartsheet_export(client, folder), folder / "latest.xlsx")
                self.assertEqual([call.args[1:] for call in click.call_args_list], [(1, 1), (3, 3)])
                self.assertIn((client, 2, 2), [call.args for call in move.call_args_list])

    def test_sync_save_preserves_classification_label(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plain, labeled = root / "plain.xlsx", root / "labeled.xlsx"
            Workbook().save(plain)
            label_part = "docMetadata/LabelInfo.xml"
            label = b'<labelList xmlns="urn:test"/>'
            with zipfile.ZipFile(plain) as source, zipfile.ZipFile(labeled, "w") as target:
                for item in source.infolist():
                    data = source.read(item.filename)
                    if item.filename == "_rels/.rels":
                        rels = ElementTree.fromstring(data)
                        ElementTree.SubElement(rels, "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship", {
                            "Id": "rId1", "Type": "http://schemas.microsoft.com/office/2020/02/relationships/classificationlabels", "Target": label_part})
                        data = ElementTree.tostring(rels, encoding="utf-8", xml_declaration=True)
                    if item.filename == "[Content_Types].xml":
                        types = ElementTree.fromstring(data)
                        ElementTree.SubElement(types, "{http://schemas.openxmlformats.org/package/2006/content-types}Override", {
                            "PartName": "/" + label_part, "ContentType": "application/vnd.ms-office.classificationlabels+xml"})
                        data = ElementTree.tostring(types, encoding="utf-8", xml_declaration=True)
                    target.writestr(item, data)
                target.writestr(label_part, label)
            book = load_workbook(labeled)
            book.active["A1"] = "updated"
            _save_sync_workbook(book, labeled)
            book.close()
            with zipfile.ZipFile(labeled) as saved:
                self.assertEqual(saved.read(label_part), label)
                rels = ElementTree.fromstring(saved.read("_rels/.rels"))
                ids = [rel.get("Id") for rel in rels]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertTrue(any(rel.get("Target") == label_part for rel in rels))
                types = ElementTree.fromstring(saved.read("[Content_Types].xml"))
                self.assertTrue(any(entry.get("PartName") == "/" + label_part for entry in types))
            saved_book = load_workbook(labeled)
            self.assertEqual(saved_book.active["A1"].value, "updated")
            saved_book.close()

    def test_external_sso_is_not_treated_as_authenticated(self):
        with patch.object(smartsheet_login, "_eval_value", return_value="https://sso.example.com/authorize"), \
             patch.object(smartsheet_login.time, "sleep"), \
             patch.object(smartsheet_login, "_wait_for_login", return_value="LOGIN_FAILED") as wait:
            self.assertEqual(smartsheet_login.smartsheet_login(Mock(), "user", "password", 5), "LOGIN_FAILED")
            wait.assert_called_once()

    def test_issue_statuses_preserve_mappings_and_extend_formulas(self):
        sheet = Workbook().active
        sheet.append(["Last Refreshed"])
        sheet.append(["Git Issue ID", "Git Issue Title", "Action ID"])
        sheet.append([1, "=VLOOKUP(A3,'GitHub Export'!$A$2:$B$10,2,FALSE)", 99])
        sheet["D3"] = ArrayFormula("D3", "=IF(A3=0,0,SUM('Smart Sheet Export'!$A$2:$A$10))")
        _sync_issue_statuses(sheet, ["IssueID"], [["1"], ["2"], ["2"]], 20, 30)
        self.assertEqual(sheet.max_row, 4)
        self.assertEqual(sheet["C3"].value, 99)
        self.assertIsNone(sheet["C4"].value)
        self.assertEqual(sheet["A4"].value, 2)
        self.assertIn("A4", sheet["B4"].value)
        self.assertIn("$B$20", sheet["B3"].value)
        self.assertIn("$B$20", sheet["B4"].value)
        self.assertEqual(sheet["D4"].value.ref, "D4")
        self.assertIn("$A$30", sheet["D4"].value.text)

    def test_load_updates_workbook_and_reconciled_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            github_dir, sheet_dir = root / "github", root / "sheet"
            github_dir.mkdir(); sheet_dir.mkdir()
            master = root / "tracker.xlsx"
            book = Workbook()
            github = book.active; github.title = "GitHub Export"
            github.append(["IssueID", "Title", "Status", "AssignedTo", "Old Project Field"])
            github.append([1, "Old title", "OPEN", "Old owner", "Stale"])
            github.append([3, "Removed issue", "OPEN", "Former owner"])
            github.add_table(Table(displayName="GitHubExport", ref="A1:E3"))
            smartsheet = book.create_sheet("Smart Sheet Export")
            smartsheet.append(["Action ID", "Action Title (Brief)"])
            smartsheet.append([10, "Action"])
            smartsheet.append([11, "Removed action"])
            smartsheet.add_table(Table(displayName="SmartSheetExport", ref="A1:B3"))
            statuses = book.create_sheet("Issue Statuses")
            statuses.append([None, "Last Refreshed: old"])
            statuses.append(["Git Issue ID", "Git Issue Title", "Smart Sheet Action ID"])
            statuses.append([1, "=VLOOKUP(A3,'GitHub Export'!$A$2:$B$3,2,FALSE)", 10])
            statuses.append([3, "=VLOOKUP(A4,'GitHub Export'!$A$2:$B$3,2,FALSE)", 11])
            statuses.add_table(Table(displayName="IssueStatus", ref="A2:C4"))
            book.save(master)
            with open(github_dir / "github_issues_export.csv", "w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerows([["IssueID", "Title", "Status", "AssignedTo"], [1, "Updated title", "CLOSED", ""], [2, "New issue", "OPEN", "New owner"]])
            exported = Workbook()
            exported.active.append(["Action ID", "Action Title (Brief)"])
            exported.active.append([10, "Action"])
            exported.save(sheet_dir / "sheet.xlsx")
            unrelated = Workbook()
            unrelated.active.append(["Action ID", "Action Title (Brief)"])
            unrelated.active.append([10, "Wrong source"])
            unrelated.save(sheet_dir / "unrelated.xlsx")
            env = {"MASTER_EXCEL_PATH": str(master), "GITHUB_DOWNLOAD_PATH": str(github_dir),
                   "SMARTSHEET_DOWNLOAD_PATH": str(sheet_dir), "LOAD_MODE": "upsert",
                   "GITHUB_MERGE_KEY": "IssueID", "SMARTSHEET_MERGE_KEY": "Action ID"}
            with patch.dict(os.environ, env):
                self.assertTrue(data_load_service(require_both=True, github_file=github_dir / "github_issues_export.csv", smartsheet_file=sheet_dir / "sheet.xlsx"))
            data = load_workbook_data(master)
            defects = {defect.github_issue_id: defect for defect in reconcile(data, "owner/repo")}
            self.assertEqual(set(defects), {"1", "2"})
            self.assertEqual(defects["1"].defect_title, "Updated title")
            self.assertEqual(defects["1"].github_status, "CLOSED")
            self.assertIsNone(defects["1"].assigned_developer)
            self.assertEqual(defects["2"].defect_title, "New issue")
            self.assertEqual({row["issue_id"] for row in data.github_rows}, {"1", "2"})
            self.assertEqual({row["action_id"] for row in data.smartsheet_rows}, {"10"})
            self.assertEqual({row["git_issue_id"] for row in data.issue_status_rows}, {"1", "2"})
            book = load_workbook(master)
            self.assertEqual(book["Issue Statuses"]["C3"].value, 10)
            self.assertIsNone(book["Issue Statuses"]["A4"].value)
            self.assertIsNone(book["GitHub Export"]["E2"].value)
            self.assertEqual(book["Smart Sheet Export"]["B2"].value, "Action")
            self.assertEqual(book["GitHub Export"].tables["GitHubExport"].ref, "A1:E3")
            self.assertEqual(book["Smart Sheet Export"].tables["SmartSheetExport"].ref, "A1:B2")
            self.assertEqual(book["Issue Statuses"].tables["IssueStatus"].ref, "A2:C5")
            self.assertTrue(book.calculation.fullCalcOnLoad)
            book.close()

    def test_duplicate_start_is_rejected(self):
        with patch.object(dashboard, "get_store", return_value=self.store), patch.object(dashboard.threading, "Thread") as thread:
            self.assertEqual(dashboard.start_data_sync({})["status"], "running")
            thread.return_value.start.assert_called_once()
            with self.assertRaises(HTTPException) as error:
                dashboard.start_data_sync({})
        self.assertEqual(error.exception.status_code, 409)

    def test_sync_only_stops_on_failures_without_starting_dashboard(self):
        cases = [("github.csv", "sheet.xlsx", True, False, True),
                 (None, "sheet.xlsx", True, False, False),
                 ("github.csv", None, True, False, False),
                 ("github.csv", "sheet.xlsx", False, False, False),
                 ("github.csv", "sheet.xlsx", True, True, False)]
        for github, smartsheet, loaded, port_busy, success in cases:
            with self.subTest(github=github, smartsheet=smartsheet, loaded=loaded, port_busy=port_busy):
                with patch.dict(os.environ, {"GITHUB_USERNAME": "user", "GITHUB_PASSWORD": "pass", "GITHUB_TOKEN": "token"}), \
                     patch.object(sys, "argv", ["main.py", "--sync-only"]), \
                     patch.object(orchestrator, "_start_run_logging"), \
                     patch.object(orchestrator, "load_dotenv"), \
                     patch.object(orchestrator, "_wait_for_port", return_value=port_busy), \
                     patch.object(orchestrator, "find_browser", return_value="browser"), \
                     patch.object(orchestrator.Path, "mkdir"), \
                     patch.object(orchestrator, "github_service", return_value=github), \
                     patch.object(orchestrator, "smartsheet_service", return_value=smartsheet), \
                     patch.object(orchestrator, "data_load", return_value=loaded), \
                     patch.object(orchestrator, "dashboard_service") as start_dashboard:
                    if success:
                        orchestrator.main()
                    else:
                        with self.assertRaises(SystemExit):
                            orchestrator.main()
                    start_dashboard.assert_not_called()


if __name__ == "__main__":
    unittest.main()