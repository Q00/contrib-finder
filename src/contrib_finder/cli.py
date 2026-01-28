"""CLI entry point for contrib-finder."""

import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from . import __version__
from .models import Complexity, OpportunityType
from .opportunity_finder import OpportunityFinder


console = Console()


def complexity_color(complexity: Complexity) -> str:
    """Get color for complexity level."""
    return {
        Complexity.TRIVIAL: "green",
        Complexity.EASY: "cyan",
        Complexity.MEDIUM: "yellow",
        Complexity.HARD: "red",
    }[complexity]


def type_emoji(opp_type: OpportunityType) -> str:
    """Get emoji for opportunity type."""
    return {
        OpportunityType.GOOD_FIRST_ISSUE: "🎯",
        OpportunityType.BUG_FIX: "🐛",
        OpportunityType.UNTESTED_FUNCTION: "🧪",
        OpportunityType.MISSING_ERROR_HANDLING: "⚠️",
        OpportunityType.MISSING_DOCSTRING: "📝",
        OpportunityType.TODO_COMMENT: "📌",
        OpportunityType.DEPRECATED_CODE: "🗑️",
    }.get(opp_type, "•")


@click.group()
@click.version_option(version=__version__)
def main():
    """Find beginner-friendly contribution opportunities in open source codebases.

    This tool analyzes both GitHub issues and code structure to identify
    opportunities suitable for first-time contributors.
    """
    pass


@main.command()
@click.argument("repo_path", type=click.Path(exists=True), default=".")
@click.option(
    "--limit", "-n",
    default=10,
    help="Maximum number of opportunities to show",
)
@click.option(
    "--type", "-t",
    "filter_type",
    type=click.Choice([t.value for t in OpportunityType]),
    help="Filter by opportunity type",
)
@click.option(
    "--complexity", "-c",
    "filter_complexity",
    type=click.Choice([c.value for c in Complexity]),
    help="Filter by maximum complexity",
)
@click.option(
    "--offline/--online",
    default=False,
    help="Run in offline mode (skip GitHub API calls)",
)
@click.option(
    "--json", "output_json",
    is_flag=True,
    help="Output results as JSON",
)
@click.option(
    "--verbose", "-v",
    is_flag=True,
    help="Show verbose output",
)
@click.option(
    "--deep-parse-limit",
    default=100,
    help="Maximum number of files to deep parse (default: 100)",
)
def analyze(
    repo_path: str,
    limit: int,
    filter_type: Optional[str],
    filter_complexity: Optional[str],
    offline: bool,
    output_json: bool,
    verbose: bool,
    deep_parse_limit: int,
):
    """Analyze a repository for contribution opportunities.

    REPO_PATH is the path to the repository to analyze (default: current directory).
    """
    repo_path = Path(repo_path).resolve()

    if not (repo_path / ".git").exists():
        console.print(
            "[yellow]Warning:[/] Not a git repository. Some features may be limited.",
        )

    console.print(
        Panel.fit(
            f"[bold cyan]Contrib-Finder[/] v{__version__}\n"
            f"Analyzing: [green]{repo_path}[/]",
            title="🔍 Analysis",
        )
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing repository...", total=None)

        finder = OpportunityFinder(str(repo_path), use_github_api=not offline)
        result = finder.analyze(max_deep_parse_files=deep_parse_limit)

        progress.remove_task(task)

    # Show summary
    console.print()
    console.print(
        f"[bold]Analysis Complete[/] in [cyan]{result.analysis_time_seconds:.2f}s[/]"
    )
    console.print(
        f"  Files scanned: [green]{result.total_files}[/]  |  "
        f"Lines of code: [green]{result.total_lines:,}[/]  |  "
        f"Files deep-parsed: [cyan]{result.files_deep_parsed}[/]"
    )
    console.print(
        f"  Opportunities found: [yellow]{len(result.opportunities)}[/]"
    )
    console.print()

    # Filter opportunities
    opportunities = result.opportunities

    if filter_type:
        opportunities = [
            o for o in opportunities
            if o.opportunity_type.value == filter_type
        ]

    if filter_complexity:
        max_complexity = Complexity(filter_complexity)
        complexity_order = [Complexity.TRIVIAL, Complexity.EASY, Complexity.MEDIUM, Complexity.HARD]
        max_idx = complexity_order.index(max_complexity)
        opportunities = [
            o for o in opportunities
            if complexity_order.index(o.complexity) <= max_idx
        ]

    # Sort and limit
    top_opportunities = sorted(
        opportunities,
        key=lambda o: (-o.confidence_score, o.complexity.value),
    )[:limit]

    if output_json:
        import json
        output = {
            "repo_path": str(repo_path),
            "analysis_time_seconds": result.analysis_time_seconds,
            "total_files": result.total_files,
            "total_lines": result.total_lines,
            "opportunities": [
                {
                    "type": o.opportunity_type.value,
                    "title": o.title,
                    "description": o.description,
                    "complexity": o.complexity.value,
                    "confidence_score": o.confidence_score,
                    "locations": [
                        {
                            "file": loc.file_path,
                            "line_start": loc.line_start,
                            "line_end": loc.line_end,
                            "function": loc.function_name,
                        }
                        for loc in o.locations
                    ],
                    "issue_url": o.related_issue.url if o.related_issue else None,
                }
                for o in top_opportunities
            ],
        }
        console.print_json(data=output)
        return

    # Display opportunities
    if not top_opportunities:
        console.print("[yellow]No opportunities found matching your criteria.[/]")
        return

    console.print(f"[bold]Top {len(top_opportunities)} Opportunities:[/]")
    console.print()

    for i, opp in enumerate(top_opportunities, 1):
        emoji = type_emoji(opp.opportunity_type)
        color = complexity_color(opp.complexity)

        # Create opportunity panel
        title = f"{emoji} [{color}]{opp.complexity.value.upper()}[/] {opp.title}"

        content_lines = []

        # Type badge
        content_lines.append(
            f"[dim]Type:[/] {opp.opportunity_type.value.replace('_', ' ').title()}"
        )

        # Description (truncated)
        desc = opp.description.replace("\n", " ")[:200]
        if len(opp.description) > 200:
            desc += "..."
        content_lines.append(f"\n{desc}")

        # Locations
        if opp.locations:
            content_lines.append("\n[dim]Locations:[/]")
            for loc in opp.locations[:3]:
                content_lines.append(f"  • [cyan]{loc}[/]")
            if len(opp.locations) > 3:
                content_lines.append(f"  [dim]...and {len(opp.locations) - 3} more[/]")

        # Issue link
        if opp.related_issue:
            content_lines.append(f"\n[dim]Issue:[/] [link={opp.related_issue.url}]{opp.related_issue.url}[/]")

        # Confidence
        if verbose:
            content_lines.append(f"\n[dim]Confidence:[/] {opp.confidence_score:.0%}")

        console.print(
            Panel(
                "\n".join(content_lines),
                title=title,
                title_align="left",
                border_style=color,
            )
        )
        console.print()


@main.command()
@click.argument("repo_path", type=click.Path(exists=True), default=".")
def summary(repo_path: str):
    """Show a quick summary of the repository structure."""
    repo_path = Path(repo_path).resolve()

    from .code_parser import TieredCodeParser

    parser = TieredCodeParser(str(repo_path))

    console.print(f"\n[bold]Repository:[/] {repo_path}\n")

    lang_stats: dict[str, dict[str, int]] = {}
    total_lines = 0
    total_files = 0

    for file_info in parser.tier1_scan():
        total_files += 1
        total_lines += file_info.line_count

        if file_info.language not in lang_stats:
            lang_stats[file_info.language] = {"files": 0, "lines": 0}

        lang_stats[file_info.language]["files"] += 1
        lang_stats[file_info.language]["lines"] += file_info.line_count

    table = Table(title="Language Distribution")
    table.add_column("Language", style="cyan")
    table.add_column("Files", justify="right")
    table.add_column("Lines", justify="right")
    table.add_column("Percentage", justify="right")

    for lang, stats in sorted(lang_stats.items(), key=lambda x: -x[1]["lines"]):
        pct = (stats["lines"] / total_lines * 100) if total_lines > 0 else 0
        table.add_row(
            lang,
            str(stats["files"]),
            f"{stats['lines']:,}",
            f"{pct:.1f}%",
        )

    table.add_section()
    table.add_row(
        "[bold]Total[/]",
        f"[bold]{total_files}[/]",
        f"[bold]{total_lines:,}[/]",
        "[bold]100%[/]",
    )

    console.print(table)
    console.print()


@main.command()
@click.argument("repo_path", type=click.Path(exists=True), default=".")
@click.option(
    "--offline/--online",
    default=False,
    help="Run in offline mode (use cached issues)",
)
def issues(repo_path: str, offline: bool):
    """List GitHub issues labeled as good first issues."""
    repo_path = Path(repo_path).resolve()

    from .issue_parser import GitHubIssueFetcher

    fetcher = GitHubIssueFetcher(str(repo_path), use_api=not offline)

    console.print(f"\n[bold]Fetching issues for:[/] {repo_path}\n")

    good_first_labels = ["good first issue", "good-first-issue", "beginner"]
    issues_list = fetcher.fetch_issues(labels=good_first_labels, limit=20)

    if not issues_list:
        console.print("[yellow]No good first issues found.[/]")
        console.print("[dim]Tip: Try running with --online to fetch from GitHub API[/]")
        return

    table = Table(title="Good First Issues")
    table.add_column("#", style="cyan", width=6)
    table.add_column("Title", style="white", max_width=60)
    table.add_column("Labels", style="yellow")

    for issue in issues_list:
        labels = ", ".join(issue.labels[:3])
        if len(issue.labels) > 3:
            labels += f" +{len(issue.labels) - 3}"

        table.add_row(
            str(issue.number),
            issue.title[:57] + "..." if len(issue.title) > 60 else issue.title,
            labels,
        )

    console.print(table)
    console.print(f"\n[dim]Found {len(issues_list)} issues[/]")


if __name__ == "__main__":
    main()
