#!/usr/bin/env python3
"""
BFSI Data Crawler — CLI entry point

Usage examples:
  python main.py sources                                  # list all configured sources
  python main.py run                                      # crawl everything
  python main.py run --source cafef vneconomy            # specific sources
  python main.py run --group bfsi_native                 # a whole group
  python main.py run --tier 1                            # all tier-1 sources
  python main.py run --language en                       # English sources only
  python main.py run --source cafef --fetch-content      # also scrape full article text
  python main.py export --format json                    # export all to JSON
  python main.py export --format csv --source vneconomy # export one source to CSV
  python main.py stats                                   # DB statistics
"""
import logging
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.table import Table
from rich import box
from rich.logging import RichHandler

console = Console()

# ── Logging ──────────────────────────────────────────────────────────────────

def _setup_logging(verbose: bool):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[RichHandler(console=console, show_path=False, markup=True)],
    )
    # Silence noisy third-party loggers
    for noisy in ("urllib3", "charset_normalizer", "feedparser"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


# ── CLI ───────────────────────────────────────────────────────────────────────

@click.group()
@click.option("--verbose", "-v", is_flag=True, default=False, help="Debug logging")
@click.pass_context
def cli(ctx, verbose):
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose
    _setup_logging(verbose)


# ── sources ───────────────────────────────────────────────────────────────────

@cli.command("sources")
@click.option("--group", default=None, help="Filter by group")
@click.option("--type", "crawler_type", default=None, help="rss or html")
@click.pass_context
def cmd_sources(ctx, group, crawler_type):
    """List all configured crawl sources."""
    from src.crawler_manager import CrawlerManager
    mgr = CrawlerManager()
    sources = mgr.list_sources()

    if group:
        sources = [s for s in sources if s["group"] == group]
    if crawler_type:
        sources = [s for s in sources if s["type"] == crawler_type]

    t = Table(title=f"BFSI Sources ({len(sources)})", box=box.SIMPLE_HEAVY)
    t.add_column("ID", style="cyan", no_wrap=True)
    t.add_column("Name", style="bold")
    t.add_column("Type", style="yellow")
    t.add_column("Tier", justify="center")
    t.add_column("Group", style="dim")
    t.add_column("Lang", justify="center")

    for s in sources:
        tier_color = {1: "green", 2: "yellow", 3: "dim"}.get(s["tier"], "white")
        t.add_row(
            s["id"],
            s["name"],
            s["type"],
            f"[{tier_color}]{s['tier']}[/{tier_color}]",
            s["group"],
            s["language"],
        )
    console.print(t)


# ── run ───────────────────────────────────────────────────────────────────────

@cli.command("run")
@click.option("--source", "-s", multiple=True, help="Source ID(s) to crawl (repeatable, e.g. -s cafef -s ndh)")
@click.option("--group", "-g", multiple=True, help="Group(s) to crawl")
@click.option("--tier", "-t", multiple=True, type=int, help="Tier(s) to crawl (1, 2, 3)")
@click.option("--language", "-l", default=None, help="Language filter: vi or en")
@click.option("--fetch-content", is_flag=True, default=False, help="Also scrape full article text")
@click.option("--no-save", is_flag=True, default=False, help="Do not persist to DB")
@click.option("--delay", default=1.2, show_default=True, help="Seconds between requests")
@click.pass_context
def cmd_run(ctx, source, group, tier, language, fetch_content, no_save, delay):
    """Crawl BFSI sources and save articles to the database."""
    from src.crawler_manager import CrawlerManager

    mgr = CrawlerManager(delay=delay, fetch_content=fetch_content)

    console.rule("[bold cyan]BFSI Crawler starting[/]")

    articles, per_source = mgr.run(
        source_ids=list(source) or None,
        groups=list(group) or None,
        tiers=list(tier) or None,
        language=language,
        save=not no_save,
    )

    # Summary table
    t = Table(title="Crawl Summary", box=box.SIMPLE_HEAVY)
    t.add_column("Source", style="cyan")
    t.add_column("Total", justify="right")
    t.add_column("New", justify="right", style="green")
    t.add_column("Dupes", justify="right", style="dim")

    total_all, total_new = 0, 0
    for src_id, stats in per_source.items():
        t.add_row(src_id, str(stats["total"]), str(stats["new"]), str(stats["duplicates"]))
        total_all += stats["total"]
        total_new += stats["new"]

    t.add_section()
    t.add_row("[bold]TOTAL[/]", str(total_all), str(total_new), "")
    console.print(t)

    if not no_save:
        console.print(f"\n[green]Saved {total_new} new articles[/] to [dim]data/bfsi.db[/]")


# ── export ────────────────────────────────────────────────────────────────────

@cli.command("export")
@click.option("--format", "fmt", default="json", show_default=True, type=click.Choice(["json", "csv"]))
@click.option("--source", "-s", default=None, help="Filter by source ID")
@click.option("--topic", default=None, help="Filter by topic")
@click.option("--group", default=None, help="Filter by group")
@click.option("--language", "-l", default=None, help="Filter by language")
@click.option("--output", "-o", default=None, help="Output filename (auto-generated if omitted)")
@click.pass_context
def cmd_export(ctx, fmt, source, topic, group, language, output):
    """Export articles from the database to JSON or CSV."""
    from src.storage import Storage
    store = Storage()

    filters = {}
    if source:
        filters["source_id"] = source
    if topic:
        filters["topic"] = topic
    if group:
        filters["group"] = group
    if language:
        filters["language"] = language

    if fmt == "json":
        path = store.export_json(filename=output, **filters)
    else:
        path = store.export_csv(filename=output, **filters)

    console.print(f"[green]Exported to[/] [bold]{path}[/]")


# ── stats ─────────────────────────────────────────────────────────────────────

@cli.command("stats")
@click.pass_context
def cmd_stats(ctx, **_):
    """Show article counts by source and topic."""
    from src.storage import Storage
    store = Storage()
    s = store.stats()

    console.print(f"\n[bold cyan]Total articles:[/] {s['total']:,}\n")

    t1 = Table(title="By Source", box=box.SIMPLE)
    t1.add_column("Source", style="cyan")
    t1.add_column("Count", justify="right")
    for row in s["by_source"]:
        t1.add_row(row["source_name"], str(row["n"]))
    console.print(t1)

    t2 = Table(title="By Topic", box=box.SIMPLE)
    t2.add_column("Topic", style="yellow")
    t2.add_column("Count", justify="right")
    for row in s["by_topic"]:
        t2.add_row(row["topic"], str(row["n"]))
    console.print(t2)


# ── entry ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli()
