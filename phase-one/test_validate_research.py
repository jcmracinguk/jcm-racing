import unittest
from copy import deepcopy
from validate_research import check

def fixture():
    t="2026-12-03T08:00:00+00:00"
    runners=[dict(horse_id=h,assessment="Synthetic assessment",evidence_ids=["e"],material_gaps=[]) for h in ["a","b"]]
    return dict(schema_version="0.1",methodology="evidence_and_price_review_v4_2026-11-05",timezone="Europe/London",race_id="synthetic",scheduled_off="2026-12-03T12:00:00+00:00",field=[dict(horse_id=h,name=h,status="declared") for h in ["a","b"]],evidence=[dict(id="e",source_url="https://example.invalid",observation="Synthetic only",retrieved_at=t)],reports=[dict(role=role,completed_at=t,input_snapshot_sha256="a"*64,runners=deepcopy(runners),shortlist=["a"],important_passes=[]) for role in ["primary","independent"]],challenge=dict(horse_id="a",strongest_winning_case="Synthetic countercase",weakening_evidence_ids=["e"],unresolved_material_objection=False),price=dict(horse_id="a",market_id="m",selection_id="s",side="LAY",odds=4.0,available_gbp=100,retrieved_at=t,delay_status="delayed",provenance="synthetic"),qa=dict(decision="pick",reason_codes=["SYNTHETIC"],reviewed_at=t))

class Checks(unittest.TestCase):
    def test_valid(self):
        result=check(fixture())
        self.assertTrue(result["structural_pass"],result)
        self.assertFalse(result["publication_authorized"])
    def test_defects(self):
        cases=[
            ("FIELD_COVERAGE",lambda r:r["reports"][0]["runners"].pop()),
            ("FIELD_DUPLICATE_OR_EMPTY",lambda r:r["field"].append(r["field"][0])),
            ("UNKNOWN_EVIDENCE",lambda r:r["reports"][0]["runners"][0].update(evidence_ids=["missing"])),
            ("MATERIAL_GAP",lambda r:r["reports"][0]["runners"][0].update(material_gaps=["fitness"])),
            ("REPORT_ROLES",lambda r:r["reports"][1].update(role="primary")),
            ("SNAPSHOT_MISMATCH",lambda r:r["reports"][1].update(input_snapshot_sha256="b"*64)),
            ("POST_OFF_REPORT",lambda r:r["reports"][0].update(completed_at=r["scheduled_off"])),
            ("UNRESOLVED_OBJECTION",lambda r:r["challenge"].update(unresolved_material_objection=True)),
            ("INDEPENDENT_DISAGREEMENT",lambda r:r["reports"][1].update(shortlist=[])),
            ("PRICE_IDENTITY_OR_SIDE",lambda r:r["price"].update(horse_id="b")),
            ("INVALID_PRICE",lambda r:r["price"].update(odds=0)),
            ("UNKNOWN_DELAY",lambda r:r["price"].update(delay_status="unknown")),
            ("MALFORMED_OR_INCOMPLETE",lambda r:r.pop("price")),
        ]
        for code,mutate in cases:
            with self.subTest(code=code):
                r=fixture()
                mutate(r)
                result=check(r)
                self.assertFalse(result["structural_pass"])
                self.assertIn(code,result["errors"])
                self.assertFalse(result["publication_authorized"])
    def test_veto_never_publishes(self):
        r=fixture()
        r["qa"]["decision"]="reject"
        self.assertFalse(check(r)["publication_authorized"])

if __name__=="__main__":
    unittest.main()
