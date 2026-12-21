"""Synthetic tests; no extracted private text, formulas or workbook required."""
import json
import unittest

from app.javiera_induction_formula import (
    InductionFormulaError, compile_formula, evaluate_formula,
)


class InductionFormulaTests(unittest.TestCase):
    def check(self, formula, fields, result):
        tree = json.loads(json.dumps(compile_formula(formula)))
        self.assertEqual(evaluate_formula(tree, fields), result)
        self.assertNotIn("Datos Contrato", json.dumps(tree))

    def test_absolute_fields_and_escaped_quotes(self):
        self.check('="Demo ""QA"": "&\'Datos Contrato\'!$C$17',
                   {"worker.name": "Persona sintética"}, 'Demo "QA": Persona sintética')
        self.check("='Datos Contrato'!D30", {"site.name": "QA"}, "QA")

    def test_padded_date_and_repeated_spaces(self):
        self.check("""=RIGHT("0"&DAY('Datos Contrato'!$C$40),2)&"/"&RIGHT("0"&MONTH('Datos Contrato'!C40),2)&"/"&YEAR('Datos Contrato'!C40)&REPT(" ",3)&CHAR(10)&"OK" """,
                   {"event.date": "2028-02-09"}, "09/02/2028   \nOK")

    def test_zero_and_larger_right_counts(self):
        self.check('=RIGHT("ABC",0)&RIGHT("XYZ",9)&REPT("x",0)', {}, "XYZ")

    def test_blank_and_invalid_dates(self):
        self.check("='Datos Contrato'!C5", {}, "")
        tree = compile_formula("=DAY('Datos Contrato'!C40)")
        for v in ("", "2026-02-29", "2026-2-1", "0000-01-01"):
            with self.subTest(v=v), self.assertRaises(InductionFormulaError):
                evaluate_formula(tree, {"event.date": v})

    def test_fail_closed_for_unsupported_syntax(self):
        for expression in (
            "=TODAY()", '=HYPERLINK("x","y")', "='Other'!C5", "='Datos Contrato'!C99",
            "='[outside]Datos Contrato'!C5", "='Datos Contrato'!C5:C6", "=1+2",
            "=CHAR(9)", '=RIGHT("x",-1)', '=RIGHT("x",2,3)', '=REPT("x",DAY(1))',
            "=DAY('Datos Contrato'!C5)", '="x" &', '="x" ignored', "=",
        ):
            with self.subTest(expression=expression), self.assertRaises(InductionFormulaError):
                compile_formula(expression)

    def test_evaluator_rechecks_compiled_tree(self):
        for node in (
            ["field", "unknown.secret"], ["call", "EXEC", []],
            ["call", "CHAR", [["int", 0]]], ["call", "DAY", [["field", "worker.name"]]],
            ["call", "REPT", [["text", "xx"], ["int", 32767]]],
            ["int", True], ["concat", [["text", "x"]]], ["text", "x\0y"],
        ):
            with self.subTest(node=node), self.assertRaises(InductionFormulaError):
                evaluate_formula(node, {})

    def test_excessive_depth_and_text(self):
        formula = "=" + "RIGHT("*20 + '"x"' + ",1)"*20
        with self.assertRaises(InductionFormulaError):
            compile_formula(formula)
        with self.assertRaises(InductionFormulaError):
            evaluate_formula(["field", "worker.name"], {"worker.name": "x"*32768})

    def test_user_text_is_data_not_executed(self):
        tree = compile_formula("='Datos Contrato'!C5")
        self.assertEqual(evaluate_formula(tree, {"employer.name": '=SOMETHING("x")'}), '=SOMETHING("x")')


if __name__ == "__main__":
    unittest.main()
