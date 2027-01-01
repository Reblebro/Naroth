"""Kind tests for the plural-constant mutation.

A plural-constant mutation moves one lowercase noun between its two numbers.
It may fire only when the two compared strings differ by that one word.
"""

import unittest

from naroth_cli import native_planner


class TestPluralForms(unittest.TestCase):
    def test_forms_of_a_plural_word(self):
        self.assertIn("argument", native_planner._plural_forms("arguments"))

    def test_forms_of_a_singular_word(self):
        self.assertIn("arguments", native_planner._plural_forms("argument"))

    def test_forms_of_an_ies_word(self):
        self.assertIn("entry", native_planner._plural_forms("entries"))

    def test_no_forms_for_a_sentence(self):
        self.assertEqual([], native_planner._plural_forms("takes no arguments"))

    def test_no_forms_for_a_short_word(self):
        self.assertEqual([], native_planner._plural_forms("is"))


class TestPluralFiring(unittest.TestCase):
    def test_fires_on_one_noun_number_difference(self):
        text = "'x takes 2 arguments: a, b' != 'x takes 2 argument: a, b'"
        self.assertTrue(native_planner._plural_firing(text))

    def test_fires_when_the_other_side_holds_the_plural(self):
        text = "'2 files' == '2 file'"
        self.assertTrue(native_planner._plural_firing(text))

    def test_fires_on_a_containment_check(self):
        text = "'takes 1 argument:' in 'x takes 1 arguments: a, b'"
        self.assertTrue(native_planner._plural_firing(text))

    def test_does_not_fire_on_a_number_difference(self):
        text = "'4 files' != '2 files'"
        self.assertFalse(native_planner._plural_firing(text))

    def test_does_not_fire_on_two_word_differences(self):
        text = "'2 files here' != '3 file there'"
        self.assertFalse(native_planner._plural_firing(text))

    def test_does_not_fire_on_an_unrelated_word_change(self):
        text = "'2 files' != '2 folders'"
        self.assertFalse(native_planner._plural_firing(text))

    def test_does_not_fire_on_empty_text(self):
        self.assertFalse(native_planner._plural_firing(""))


if __name__ == "__main__":
    unittest.main()