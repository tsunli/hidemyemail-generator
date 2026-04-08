#!/usr/bin/env python3

import asyncio

import click

from main import DEFAULT_LABEL, generate


@click.group()
def cli():
    pass


@click.command()
@click.option("--count", default=5, help="How many emails to generate", type=int)
@click.option(
    "--label",
    default=DEFAULT_LABEL,
    show_default=True,
    help="Label used when activating emails",
)
def generatecommand(count: int, label: str):
    "Generate emails using the v2 flow"
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(generate(count, label=label))
    except KeyboardInterrupt:
        pass


cli.add_command(generatecommand, name="generate")


if __name__ == "__main__":
    cli()
