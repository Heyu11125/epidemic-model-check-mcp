"""Local stdio transport. Only inline CSV strings are accepted."""
from base64 import b64encode
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations
from pydantic import StrictFloat, StrictInt

from chart import plot
from audit_charts import audit_plot
from forecast_audit import score_forecasts, forecast_summary
from model_audit import audit_model, model_summary
from comparison_chart import comparison_plot
from sir_check import backtest, summary
from validation import compare, summary as comparison_summary

mcp = FastMCP("sir-check", log_level="WARNING")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                            idempotentHint=True, openWorldHint=False)


def _response(report, png, note):
    return CallToolResult(
        content=[
            TextContent(type="text", text=note),
            ImageContent(type="image", mimeType="image/png", data=b64encode(png).decode("ascii")),
        ],
        structuredContent=report,
    )


@mcp.tool(annotations=READ_ONLY)
def backtest_sir(csv_text: str, population: StrictInt, holdout: StrictInt = 10) -> CallToolResult:
    """Backtest a teaching SIR model on synthetic daily counts against a last-value baseline.

    Pass inline CSV with header day,active and consecutive days starting at 0.
    Active means currently infectious, never daily new or cumulative. Require 14+
    training days and at least 1 withheld day, 180 days total at most. Assume
    zero initially removed. Return RMSE in people, beta, gamma, warnings and PNG.
    Use only synthetic or public teaching series. No personal or clinical data.
    """
    try:
        report = backtest(csv_text, population, holdout)
    except ValueError as exc:
        return CallToolResult(isError=True, content=[TextContent(type="text", text=str(exc))])
    png = plot([("SIR backtest", report)])
    note = (f"{summary(report)}\nBeta {report['beta']:.5f}, gamma {report['gamma']:.5f}\n"
            + "\n".join(report["warnings"]))
    return _response(report, png, note)


@mcp.tool(annotations=READ_ONLY)
def compare_models(
    csv_text: str,
    population: StrictInt,
    holdout: StrictInt = 10,
    models: list[Literal["SIR", "SEIR", "SIRS", "SEIRS"]] | None = None,
    initial_exposed: StrictInt = 0,
    initial_removed: StrictInt = 0,
    sigma: StrictFloat | None = None,
    omega: StrictFloat | None = None,
) -> CallToolResult:
    """Compare four compartment models plus a last-value baseline on teaching data.

    Pass inline day,active CSV starting at day 0. Use daily I counts, never new
    or cumulative counts. Require 14 + 3*holdout to 180 rows. Use synthetic or
    public teaching data only. Omit models to compare all four. E and R start
    at zero by default. Models without E allocate initial_exposed to S.
    Optional sigma and omega fix daily E-to-I and R-to-S fractions where relevant.
    Otherwise estimate the rates. Choose by rolling validation before scoring
    the final holdout. Return scores, fitted rates, diagnostics and a PNG.
    """
    try:
        report = compare(csv_text, population, holdout, models, initial_exposed,
                         initial_removed, sigma, omega)
    except ValueError as exc:
        return CallToolResult(isError=True, content=[TextContent(type="text", text=str(exc))])
    return _response(report, comparison_plot(report), comparison_summary(report))


@mcp.tool(name="audit_model", annotations=READ_ONLY)
def model_tool(
    csv_text: str,
    population: StrictInt,
    model: Literal["SIR", "SEIR", "SIRS", "SEIRS"],
    holdout: StrictInt = 10,
    initial_exposed: StrictInt = 0,
    initial_removed: StrictInt = 0,
    sigma: StrictFloat | None = None,
    omega: StrictFloat | None = None,
) -> CallToolResult:
    """Assess a named compartment model without selecting a winner.

    Inline day,active CSV of synthetic or public teaching counts of current I,
    starting on day 0. Require 14 + 3*holdout to 180 rows. Never use incident
    admissions or cumulative counts. Return rolling and holdout errors against
    two benchmarks, residual diagnostics and a parameter sensitivity grid.
    Grid results are descriptive, not confidence intervals.
    """
    try:
        r = audit_model(csv_text, population, model, holdout, initial_exposed,
                        initial_removed, sigma, omega)
    except ValueError as exc:
        return CallToolResult(isError=True, content=[TextContent(type="text", text=str(exc))])
    png = audit_plot(r)
    r.pop("records")
    r["train_residual"].pop("values")
    return _response(r, png, model_summary(r))


@mcp.tool(name="score_forecasts", annotations=READ_ONLY)
def archive_tool(csv_text: str, model: str, baseline: str | None = None) -> CallToolResult:
    """Score archived count forecasts for a single region and target, with no refit.

    Inline CSV header model,reference_date,target_date,observed,median and optionally
    ,lo50,hi50,lo80,hi80,lo95,hi95. Use YYYY-MM-DD dates. Include a distinct matched
    baseline if desired. Report per-lead errors, coverage, misses, widths and WIS
    for interval forecasts. Provide public aggregate or synthetic records only.
    """
    try:
        r = score_forecasts(csv_text, model, baseline)
    except ValueError as exc:
        return CallToolResult(isError=True, content=[TextContent(type="text", text=str(exc))])
    png = audit_plot(r)
    r.pop("records")
    return _response(r, png, forecast_summary(r))


if __name__ == "__main__":
    mcp.run(transport="stdio")
