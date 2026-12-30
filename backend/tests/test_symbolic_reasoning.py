"""Purpose: verify CRE symbolic mathematics and linear algebra execution."""

from app.core.reasoning.engine import ComputationalReasoningEngine
from app.core.reasoning.intent import IntentAnalyzer, ReasoningIntent
from app.core.reasoning.modules.algebra import AlgebraModule
from app.core.reasoning.modules.linear_algebra import LinearAlgebraModule
from app.core.reasoning.parser import PromptNormalizer, TaskParser


def test_intent_analyzer_detects_symbolic_and_matrix_math() -> None:
    """Symbolic and matrix prompts should be classified without AI."""
    analyzer = IntentAnalyzer()

    assert analyzer.analyze("solve 2x + 5 = 15") is ReasoningIntent.ALGEBRA
    assert analyzer.analyze("expand (x+3) ** 4") is ReasoningIntent.ALGEBRA
    assert analyzer.analyze("factor x ** 2 - 25") is ReasoningIntent.ALGEBRA
    assert analyzer.analyze("find determinant of [[1,2],[3,4]]") is ReasoningIntent.LINEAR_ALGEBRA
    assert analyzer.analyze("find dot product [1,2,3] and [4,5,6]") is ReasoningIntent.LINEAR_ALGEBRA


def test_prompt_normalizer_preserves_symbolic_x_and_numeric_multiplication_x() -> None:
    """Normalization should distinguish variable x from multiplication x."""
    normalizer = PromptNormalizer()

    assert normalizer.normalize("Factor x\u00b2\u22129") == "factor x ** 2 - 9"
    assert normalizer.normalize("How much is 48 x 12?") == "48 * 12"


def test_parser_extracts_algebra_tasks() -> None:
    """Parser should convert natural language algebra into structured tasks."""
    parser = TaskParser()

    solve = parser.parse("Solve 2x + 5 = 15")
    expand = parser.parse("Expand (x+3)^4")
    factor = parser.parse("Factor x\u00b2\u221225")
    simplify = parser.parse("Simplify 2x+3x\u22125+7")

    assert solve.operation == "solve_linear"
    assert solve.parameters["equation"] == "2x + 5 = 15"
    assert expand.operation == "expand"
    assert expand.parameters["expression"] == "(x+3) ** 4"
    assert factor.operation == "factor"
    assert factor.parameters["expression"] == "x ** 2 - 25"
    assert simplify.operation == "simplify"
    assert simplify.parameters["expression"] == "2x+3x - 5+7"


def test_parser_extracts_linear_algebra_tasks() -> None:
    """Parser should convert matrix and vector prompts into structured tasks."""
    parser = TaskParser()

    determinant = parser.parse("Find determinant of [[1,2],[3,4]]")
    multiply = parser.parse("Multiply matrices [[1,2],[3,4]] and [[5,6],[7,8]]")
    dot = parser.parse("Find dot product [1,2,3] and [4,5,6]")

    assert determinant.operation == "determinant"
    assert determinant.parameters["matrix"] == [[1, 2], [3, 4]]
    assert multiply.operation == "matrix_multiply"
    assert multiply.parameters["right"] == [[5, 6], [7, 8]]
    assert dot.operation == "dot_product"
    assert dot.parameters["left"] == [1, 2, 3]


def test_algebra_module_executes_symbolic_operations() -> None:
    """AlgebraModule should solve deterministic symbolic tasks locally."""
    module = AlgebraModule()
    parser = TaskParser()

    assert module.execute(parser.parse("Solve 2x + 5 = 15")).answer == "x = 5"
    assert module.execute(parser.parse("Expand (x+2)^3")).answer == "x**3 + 6*x**2 + 12*x + 8"
    assert module.execute(parser.parse("Factor x\u00b2\u22129")).answer == "(x - 3)*(x + 3)"
    assert module.execute(parser.parse("Simplify 2x+3x\u22125+7")).answer == "5*x + 2"
    assert module.execute(parser.parse("Substitute x=3 in x^2+2x")).answer == "15"


def test_linear_algebra_module_executes_matrix_and_vector_operations() -> None:
    """LinearAlgebraModule should solve deterministic matrix tasks locally."""
    module = LinearAlgebraModule()
    parser = TaskParser()

    assert module.execute(parser.parse("Add matrices [[1,2],[3,4]] and [[5,6],[7,8]]")).answer == "[[6, 8], [10, 12]]"
    assert module.execute(parser.parse("Subtract matrices [[5,6],[7,8]] and [[1,2],[3,4]]")).answer == "[[4, 4], [4, 4]]"
    assert module.execute(parser.parse("Multiply matrices [[1,2],[3,4]] and [[5,6],[7,8]]")).answer == "[[19, 22], [43, 50]]"
    assert module.execute(parser.parse("Find transpose of [[1,2],[3,4]]")).answer == "[[1, 3], [2, 4]]"
    assert module.execute(parser.parse("Find determinant of [[1,2],[3,4]]")).answer == "-2"
    assert module.execute(parser.parse("Find inverse [[1,2],[3,4]]")).answer == "[[-2, 1], [3/2, -1/2]]"
    assert module.execute(parser.parse("Find rank of [[1,2],[2,4]]")).answer == "1"
    assert module.execute(parser.parse("identity matrix 3")).answer == "[[1, 0, 0], [0, 1, 0], [0, 0, 1]]"
    assert module.execute(parser.parse("zero matrix 2 3")).answer == "[[0, 0, 0], [0, 0, 0]]"
    assert module.execute(parser.parse("Find dot product [1,2,3] and [4,5,6]")).answer == "32"
    assert module.execute(parser.parse("Find cross product [1,0,0] and [0,1,0]")).answer == "[[0], [0], [1]]"


def test_engine_executes_symbolic_and_linear_algebra_without_llm() -> None:
    """The CRE should solve supported symbolic and matrix tasks locally."""
    engine = ComputationalReasoningEngine()

    algebra = engine.execute("Solve 2x + 5 = 15")
    matrix = engine.execute("Find determinant of [[1,2],[3,4]]")

    assert algebra.success is True
    assert algebra.requires_llm is False
    assert algebra.module == "AlgebraModule"
    assert algebra.metadata["local_library_used"] == "SymPy"
    assert matrix.success is True
    assert matrix.requires_llm is False
    assert matrix.module == "LinearAlgebraModule"
    assert matrix.metadata["local_library_used"] == "SymPy"
