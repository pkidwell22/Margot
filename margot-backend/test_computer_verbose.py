#!/usr/bin/env python3
"""Test computer control with verbose logging."""

import asyncio
import logging
import sys
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Set up verbose logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    stream=sys.stdout
)

# Make our loggers verbose
logging.getLogger('app.services.computer_control').setLevel(logging.DEBUG)

from app.services.mac_control.agent import MacAgent


async def on_step(step_info):
    """Callback for each step."""
    print(f"\n{'='*60}")
    print(f"STEP {step_info['step']}/{step_info['max_steps']}")
    print(f"Thinking: {step_info.get('thinking', 'N/A')}")
    print(f"Action: {step_info.get('action', 'N/A')}")
    print(f"Details: {step_info.get('details', {})}")
    print(f"{'='*60}\n")


async def main():
    # Simple task - Calculator
    task = "Open Calculator using Spotlight (Cmd+Space), then calculate a 15% tip on a $114.95 dinner bill"

    print(f"\n{'#'*70}")
    print(f"# TASK: {task}")
    print(f"{'#'*70}\n")

    agent = MacAgent(max_steps=30, step_delay=1.0)

    try:
        result = await agent.run(task, on_step=on_step)
        print(f"\n{'#'*70}")
        print(f"# RESULT: {result}")
        print(f"{'#'*70}\n")
    except KeyboardInterrupt:
        print("\n\nAborted by user!")
        agent.abort()


if __name__ == "__main__":
    asyncio.run(main())
