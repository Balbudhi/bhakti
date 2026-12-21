#!/usr/bin/env python3

import unittest

import tag_taxonomy as tags


class TagTaxonomyTests(unittest.TestCase):
    def test_alakh_and_alekha_share_one_filter_distinct_from_nirguna(self):
        self.assertEqual(tags.normalize_subject_tags(
            ["Alekha Nirañjana", "Nirguṇa", "Alakh Niranjan", "Alak Niranjan", "Alakh Nirañjana"]),
            ["Alakh Nirañjana", "Nirguṇa"])
        self.assertEqual(tags.normalize_subject_tags(["Nirguṇa"]), ["Nirguṇa"])

    def test_umbrella_aliases_preserve_order_and_are_idempotent(self) -> None:
        values = [" Nirguṇa ", "Devī", "Devi", "Shakti", "Sakti", "Śakti",
                  "Gurū", "Satguru", "Sadguru", "Guru", ""]
        expected = ["Nirguṇa", "Śakti", "Guru"]
        self.assertEqual(tags.normalize_subject_tags(values), expected)
        self.assertEqual(tags.normalize_subject_tags(expected), expected)
        self.assertEqual(values[1], "Devī")

    def test_declared_goddess_identities_keep_specific_tags_and_add_parent(self) -> None:
        identities = ["Durgā", "Kālī", "Lakṣmī", "Sarasvatī", "Pārvatī", "Sītā",
                      "Vaiṣṇo Devī", "Madhumatī Śyāmalā", "Śyāmalā", "Rādhā",
                      "Cāmuṇḍā", "Gaṅgā", "Rukmiṇī", "Bhuvaneśvarī", "Ṛddhi",
                      "Alakṣmī", "Subhadrā", "Rāī", "Śatākṣī"]
        for identity in identities:
            with self.subTest(identity=identity):
                self.assertEqual(tags.normalize_subject_tags([identity]), [identity, "Śakti"])
        self.assertEqual(tags.normalize_subject_tags(identities), [*identities, "Śakti"])

    def test_sharada_devi_has_shakti_parent_without_guru(self) -> None:
        expected = ["Śāradā Devī", "Śakti"]
        self.assertEqual(tags.normalize_subject_tags(["Śrī Śāradā Devī"]), expected)
        self.assertEqual(tags.normalize_subject_tags(expected), expected)
        self.assertEqual(tags.normalize_subject_tags(["Guru", "Śāradā Devī"]),
                         ["Guru", "Śāradā Devī", "Śakti"])


    def test_named_teacher_identities_do_not_acquire_abstract_guru_tag(self) -> None:
        for identity in ["Śirḍī Sāī", "Dattātreya", "Rāmakṛṣṇa Paramahaṃsa", "Gurū Nānak", "Rāghavendra"]:
            with self.subTest(identity=identity):
                self.assertEqual(tags.normalize_subject_tags([identity]), [identity])
                # Normalization is not a contextual migration of existing tags.
                self.assertEqual(tags.normalize_subject_tags([identity, "Guru"]), [identity, "Guru"])

    def test_ramakrishna_title_aliases_share_one_reviewed_identity(self) -> None:
        values = ["Śrī Rāmakṛṣṇa", "Rāmakṛṣṇa", "Rāmakṛṣṇa Paramahaṃsa"]
        expected = ["Rāmakṛṣṇa Paramahaṃsa"]
        self.assertEqual(tags.normalize_subject_tags(values), expected)
        self.assertEqual(tags.normalize_subject_tags(expected), expected)
        self.assertEqual(tags.merge_subject_tags([], [{"roman": "Rāmakṛṣṇa Paramahaṃsa"}]), [])

    def test_closure_applies_only_to_reviewed_explicit_names(self) -> None:
        self.assertEqual(tags.merge_subject_tags(["Sarasvatī"], [{"roman": "sarasvatī"}]),
                         ["Sarasvatī", "Śakti"])
        self.assertEqual(tags.merge_subject_tags(["Śirḍī Sāī"], [{"roman": "Śirḍī Sāī"}]),
                         ["Śirḍī Sāī"])
        self.assertEqual(tags.merge_subject_tags([], [{"roman": "sarasvatī Śirḍī Sāī"}]), [])

    def test_no_general_mother_teacher_or_author_classification(self) -> None:
        self.assertEqual(tags.merge_subject_tags([], [{"roman": "mā mātā mother guru satguru sadguru",
            "writer": "Tukārām", "singer": "Nāmadev"}]), [])
        self.assertEqual(tags.normalize_subject_tags(["Mother", "Tukārām", "Nāmadev"]),
                         ["Mother", "Tukārām", "Nāmadev"])


    def test_explicit_names_add_deity_tags(self) -> None:
        lines = [
            {"roman": "rājārāma kaho jī"},
            {"roman": "nandalālā mere nainana ke pyāre"},
            {"roman": "hari bhajana ko māna le"},
        ]
        self.assertEqual(tags.infer_named_subject_tags(lines), ["Rāma", "Kṛṣṇa"])

    def test_iast_and_common_regional_endings_do_not_escape_name_check(self) -> None:
        for name in ("Kṛṣṇa", "Krishna", "Krsna", "Gōpāla", "Govind", "Mādhav", "Dāmodar", "Murārī", "Banvārī"):
            with self.subTest(name=name):
                self.assertIn("Kṛṣṇa", tags.infer_named_subject_tags([{"roman": name}]))
        self.assertIn("Viṣṇu", tags.infer_named_subject_tags([{"roman": "Nārāyaṇ"}]))

    def test_generic_sai_does_not_claim_shirdi(self) -> None:
        self.assertNotIn("Śirḍī Sāī", tags.infer_named_subject_tags([{"roman": "bhūkhā sāīṁ"}]))
        self.assertIn("Śirḍī Sāī", tags.infer_named_subject_tags([{"roman": "Śirḍī Sāī Bābā"}]))

    def test_kali_age_does_not_claim_shakti(self) -> None:
        self.assertNotIn("Kālī", tags.infer_named_subject_tags([{"roman": "Kali yuga"}]))
        self.assertIn("Kālī", tags.infer_named_subject_tags([{"roman": "Mahākālī"}]))
        self.assertIn("Kālī", tags.infer_named_subject_tags([{"roman": "He Kālī Mā"}]))

    def test_punjabi_bhavani_verb_does_not_claim_shakti(self) -> None:
        self.assertNotIn(
            "Śakti",
            tags.infer_named_subject_tags([{"roman": "jo tudhu bhāvani ratē"}]),
        )
        self.assertIn(
            "Śakti",
            tags.infer_named_subject_tags([{"roman": "Jai Maa Bhavani"}]),
        )

    def test_merge_preserves_editorial_tags(self) -> None:
        merged = tags.merge_subject_tags(["Nirguṇa"], [{"roman": "Rāma nāma japa karanā"}])
        self.assertEqual(merged, ["Nirguṇa"])

    def test_ambiguous_candidates_never_become_assignments(self) -> None:
        for roman, explicit in [("ramā jayati", ["Lakṣmī"]),
                                ("śyāmā devī", ["Kālī"]),
                                ("durga", [])]:
            with self.subTest(roman=roman):
                self.assertEqual(tags.merge_subject_tags(explicit, [{"roman": roman}]),
                                 tags.normalize_subject_tags(explicit))
        # Compatibility helper may still return a review lead, never a verdict.
        self.assertIn("Rāma", tags.infer_named_subject_tags([{"roman": "ramā jayati"}]))

    def test_ambiguous_historical_names_are_not_inferred(self) -> None:
        inferred = tags.infer_named_subject_tags([
            {"roman": "Śāradā Mā tum hṛdaya nivāsinī"},
            {"roman": "Rāmakṛṣṇa prabhu isa yuga ke nāyaka"},
        ])
        self.assertNotIn("Śāradā Devī", inferred)
        self.assertNotIn("Śrī Rāmakṛṣṇa", inferred)

    def test_subject_tag_aliases_collapse_without_duplicates(self) -> None:
        merged = tags.merge_subject_tags(
            ["Śrī Śāradā Devī", "Śakti"],
            [{"roman": "Śāradā Mā tum hṛdaya nivāsinī"}],
        )
        self.assertEqual(merged, ["Śāradā Devī", "Śakti"])

    def test_hanuman_names_are_recognized(self) -> None:
        inferred = tags.infer_named_subject_tags([{"roman": "pavanaputra hanumāna saṅkaṭa harana"}])
        self.assertIn("Hanumān", inferred)

    def test_ganesha_names_are_recognized(self) -> None:
        inferred = tags.infer_named_subject_tags([{"roman": "gajavadan gaṇapati vināyaka"}])
        self.assertIn("Gaṇeśa", inferred)

    def test_vaishno_devi_is_both_specific_and_shakti(self) -> None:
        inferred = tags.infer_named_subject_tags([{"roman": "Vaishno Devi"}])
        self.assertIn("Śakti", inferred)
        self.assertIn("Vaiṣṇo Devī", inferred)

    def test_plain_vaishno_tag_normalizes_to_iast(self) -> None:
        merged = tags.merge_subject_tags(["Vaishno Devi"], [])
        self.assertEqual(merged, ["Vaiṣṇo Devī", "Śakti"])


if __name__ == "__main__":
    unittest.main()
