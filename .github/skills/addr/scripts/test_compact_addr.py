from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

import yaml


SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS.parents[1] / "architecture/scripts"))
import test_independent_addr as workflow
from test_design_split import fill, read, save
from design_common import FINAL, GATE, HANDOFF, KINDS, REQUEST, RESULT, addr_records, digest, validate_gate
from validate_addr import prepare_request, validate_addr, write_gate, write_handoff


class CompactAddrTests(unittest.TestCase):
    def setUp(self):
        self.flow = workflow.IndependentAddrTests()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.root = self.flow.root
        self.path = "docs/addr/ADDR-001.md"

    def render(self, constraints=False, boundary=False):
        template = (self.root / ".github/skills/addr/templates/addr.md").read_text(encoding="utf-8")
        text = fill(template, True)
        text = re.sub(r"(^## 1\. 決定内容\s*\n).*?(?=^## 2\.)",
                      r"\1\n注文IDを冪等性キーに用い、同一注文の重複登録を防ぐ。\n\n", text, flags=re.MULTILINE | re.DOTALL)
        text = re.sub(r"(^## 3\. 決定理由\s*\n).*?(?=^## 4\.)",
                      r"\1\nFR-001は再送時の重複防止を求めるが方式を指定しないため、既存注文IDで判定できる方式を採用する。\n\n",
                      text, flags=re.MULTILINE | re.DOTALL)
        text = text.replace("## 3.", "| 設計資料 | PLAN-001 TASK-001 docs/architecture/implementation-task-list.md | 判断の対象 |\n\n## 3.", 1)
        if not constraints:
            text = re.sub(r"^## 4\..*?(?=^## 5\.)", "", text, flags=re.MULTILINE | re.DOTALL)
        if not boundary:
            text = re.sub(r"^## 5\..*", "", text, flags=re.MULTILINE | re.DOTALL)
        return text

    def compact(self, constraints=False, boundary=False):
        self.flow.addr()
        self.change(self.render(constraints, boundary))

    def change(self, text):
        save(self.root, self.path, text)
        result = read(self.root, RESULT)
        result["output_artifacts"][0]["sha256"] = digest(self.root / self.path)
        save(self.root, RESULT, result)

    def current(self):
        return (self.root / self.path).read_text(encoding="utf-8")

    def validate(self):
        return validate_addr(self.root, True)

    def test_canonical_metadata_and_reference_section_are_preserved(self):
        current = (self.root / ".github/skills/addr/templates/addr.md").read_text(encoding="utf-8")
        legacy = (self.root / ".github/skills/addr/templates/addr-legacy.md").read_text(encoding="utf-8")
        self.assertEqual(legacy.split("---", 2)[1], current.split("---", 2)[1])
        self.assertEqual(12, len(yaml.safe_load(current.split("---", 2)[1])))
        reference = r"^## 2\..*?(?=^## 3\.)"
        self.assertEqual(re.search(reference, legacy, re.MULTILINE | re.DOTALL).group(),
                         re.search(reference, current, re.MULTILINE | re.DOTALL).group())

    def test_compact_document_without_optional_sections_passes(self):
        self.compact()
        self.assertEqual([], self.validate())
        self.assertNotIn("選択肢ID", self.current())
        self.assertNotIn("## 4.", self.current())
        records, errors = addr_records(self.root / "docs/addr")
        self.assertEqual([], errors)
        self.assertEqual(["FR-001"], records["ADDR-001"]["related_requirements"])

    def test_all_optional_section_combinations_pass(self):
        self.flow.addr()
        for constraints, boundary in ((True, False), (False, True), (True, True)):
            with self.subTest(constraints=constraints, boundary=boundary):
                self.change(self.render(constraints, boundary))
                self.assertEqual([], self.validate())

    def test_all_existing_design_types_pass_without_type_specific_chapters(self):
        self.compact()
        original = self.current()
        for design_type in KINDS:
            with self.subTest(design_type=design_type):
                self.change(re.sub(r'^design_type:.*$', f'design_type: "{design_type}"', original, flags=re.MULTILINE))
                self.assertEqual([], self.validate())

    def test_missing_decision_heading_fails(self):
        self.compact()
        self.change(self.current().replace("## 1. 決定内容", "## 1. 対象"))
        self.assertTrue(any("heading" in error for error in self.validate()))

    def test_empty_decision_fails(self):
        self.compact()
        self.change(re.sub(r"(^## 1\. 決定内容\s*\n).*?(?=^## 2\.)", r"\1\n", self.current(), flags=re.MULTILINE | re.DOTALL))
        self.assertTrue(any("decision/reason" in error for error in self.validate()))

    def test_not_applicable_reason_fails(self):
        self.compact()
        self.change(re.sub(r"(^## 3\. 決定理由\s*\n).*", r"\1\nなし\n", self.current(), flags=re.MULTILINE | re.DOTALL))
        self.assertTrue(any("decision/reason" in error for error in self.validate()))

    def test_empty_optional_constraints_must_be_omitted(self):
        self.compact(constraints=True)
        self.change(re.sub(r"(^## 4\.[^\n]*\n).*", r"\1\nなし\n", self.current(), flags=re.MULTILINE | re.DOTALL))
        self.assertTrue(any("Omit non-applicable" in error for error in self.validate()))

    def test_empty_boundary_table_fails(self):
        self.compact(boundary=True)
        text = self.current()
        lines = text.splitlines()
        last_row = max(index for index, line in enumerate(lines) if line.startswith("|"))
        self.change("\n".join(lines[:last_row] + lines[last_row + 1:]) + "\n")
        self.assertTrue(any("real component row" in error for error in self.validate()))

    def test_boundary_empty_cell_fails(self):
        self.compact(boundary=True)
        text = self.current()
        last_row = [line for line in text.splitlines() if line.startswith("|")][-1]
        self.change(text.replace(last_row, last_row.replace("記入済み", "", 1)))
        self.assertTrue(any("empty cell" in error for error in self.validate()))

    def test_unresolved_placeholder_fails(self):
        self.compact()
        self.change(self.current().replace("注文IDを冪等性キーに用い", "{{採用方式}}"))
        self.assertTrue(any("placeholder" in error for error in self.validate()))

    def test_missing_metadata_fails(self):
        self.compact()
        self.change(re.sub(r"^primary_decision:.*\n", "", self.current(), flags=re.MULTILINE))
        self.assertTrue(any("metadata differs" in error for error in self.validate()))

    def test_unknown_requirement_fails(self):
        self.compact()
        self.change(self.current().replace("FR-001", "FR-999"))
        self.assertTrue(any("requirement" in error for error in self.validate()))

    def test_unknown_task_fails(self):
        self.compact()
        self.change(self.current().replace("TASK-001", "TASK-999"))
        result = read(self.root, RESULT)
        result["artifact_link_updates"][0]["element_ids"] = ["TASK-999"]
        save(self.root, RESULT, result)
        self.assertTrue(any("real entity/task/file" in error for error in self.validate()))

    def test_binding_only_outside_chapter_two_fails(self):
        self.compact()
        row = "| 設計資料 | PLAN-001 TASK-001 docs/architecture/implementation-task-list.md | 判断の対象 |"
        self.change(self.current().replace(row, "").replace("## 3. 決定理由", "## 3. 決定理由\n\nPLAN-001 TASK-001 docs/architecture/implementation-task-list.md"))
        self.assertTrue(any("related-artifacts section" in error for error in self.validate()))

    def test_missing_binding_fails(self):
        self.compact()
        self.flow.update_result(artifact_link_updates=[])
        self.assertTrue(any("explicit Architecture artifact binding" in error for error in self.validate()))

    def test_reserved_id_and_source_revision_checks_are_preserved(self):
        self.compact()
        original = self.current()
        self.change(original.replace('source_revision: "rev1"', 'source_revision: "other"'))
        self.assertTrue(any("source_revision differs" in error for error in self.validate()))
        self.change(original)
        result = read(self.root, RESULT)
        result["output_artifacts"][0]["addr_id"] = "ADDR-999"
        save(self.root, RESULT, result)
        self.assertTrue(any("reserved pool" in error for error in self.validate()))

    def test_stale_document_hash_fails(self):
        self.compact()
        save(self.root, self.path, self.current() + "\n変更\n")
        self.assertTrue(any("stale hash" in error for error in self.validate()))

    def test_compact_handoff_and_gate_do_not_edit_frozen_design(self):
        self.compact()
        before = {path: (self.root / path).read_bytes() for path in (FINAL, "docs/architecture/implementation-task-list.md")}
        self.assertEqual([], write_handoff(self.root))
        self.flow.assurance("ADDR", HANDOFF)
        self.assertEqual([], write_gate(self.root))
        self.assertEqual([], validate_gate(self.root))
        self.assertEqual(before, {path: (self.root / path).read_bytes() for path in before})

    def test_traceability_reads_same_requirement_and_task_binding(self):
        self.compact()
        self.assertEqual([], write_handoff(self.root))
        audit = self.flow.trace("ADDR")
        self.assertEqual({"FR-001"}, audit.elements["ADDR-001"].req_refs)
        self.assertIn("ADDR-001", audit.elements["TASK-001"].refs)
        self.assertFalse([item for item in audit.issues if item.level == "FAIL"])

    def test_legacy_template_hash_is_part_of_gate(self):
        self.compact()
        self.assertEqual([], write_handoff(self.root))
        self.flow.assurance("ADDR", HANDOFF)
        self.assertEqual([], write_gate(self.root))
        legacy = ".github/skills/addr/templates/addr-legacy.md"
        self.assertIn(legacy, {entry["path"] for entry in read(self.root, GATE)["snapshots"]})
        save(self.root, legacy, (self.root / legacy).read_text(encoding="utf-8") + "\n変更\n")
        self.assertTrue(validate_gate(self.root))

    def test_active_legacy_and_new_compact_documents_coexist(self):
        self.flow.release()
        self.assertEqual([], prepare_request(self.root, renew=True))
        request = read(self.root, REQUEST)
        self.assertEqual("ADDR-002", request["addr_id_pool"][0])
        self.path = "docs/addr/ADDR-002.md"
        text = self.render().replace('addr_id: "ADDR-001"', 'addr_id: "ADDR-002"')
        save(self.root, self.path, text)
        result = read(self.root, RESULT)
        result["output_artifacts"] = [{"addr_id": "ADDR-002", "path": self.path, "sha256": digest(self.root / self.path)}]
        result["addr_creation_results"][0]["addr_id"] = "ADDR-002"
        result["artifact_link_updates"][0]["related_addr_id"] = "ADDR-002"
        result["unused_addr_ids"] = request["addr_id_pool"][1:]
        save(self.root, RESULT, result)
        self.assertEqual([], self.validate())
        self.assertEqual([], write_handoff(self.root))


if __name__ == "__main__":
    unittest.main()
