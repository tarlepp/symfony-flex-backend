#!/usr/bin/env python3
"""Validate GitHub Actions concurrency queues until actionlint supports them."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#
# Details:
#   Checks workflow-level and job-level queue values and rejects duplicate
#   mapping keys. A max queue requires cancel-in-progress to be absent or false.
#
# Callers:
#   Scripts:
#     - `scripts/checks/lint-workflows.sh`.
#     - `scripts/checks/tests/lint-workflows-output-test.py`.
#

import argparse
from pathlib import Path
import sys

import yaml


class UniqueKeyLoader(yaml.SafeLoader):
    """Reject ambiguous mappings rather than silently discarding duplicate keys."""

    def construct_mapping(self, node, deep=False):
        self.flatten_mapping(node)
        result = {}

        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)

            if key in result:
                raise ValueError(f"duplicate mapping key {key!r} at line {key_node.start_mark.line + 1}")

            result[key] = self.construct_object(value_node, deep=deep)

        return result


def check_concurrency(value, location):
    """Validate the queue property without replacing actionlint's other checks."""
    if not isinstance(value, dict) or "queue" not in value:
        return

    queue = value["queue"]

    if not isinstance(queue, str) or queue not in ("single", "max"):
        raise ValueError(f"Invalid concurrency queue in {location}: expected single or max")

    if queue == "max" and value.get("cancel-in-progress", False) is not False:
        raise ValueError(f"Invalid concurrency queue in {location}: max requires cancel-in-progress false")


def check_workflow(path):
    """Check all queue declarations in a single workflow."""
    workflow = yaml.load(path.read_text(), Loader=UniqueKeyLoader)

    if not isinstance(workflow, dict):
        raise ValueError("workflow must be a mapping")

    check_concurrency(workflow.get("concurrency"), "workflow")
    jobs = workflow.get("jobs", {})

    if not isinstance(jobs, dict):
        raise ValueError("jobs must be a mapping")

    for name, job in jobs.items():
        if isinstance(job, dict):
            check_concurrency(job.get("concurrency"), f"job {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflows", nargs="+", type=Path)
    args = parser.parse_args()
    status = 0

    for path in args.workflows:
        try:
            check_workflow(path)
        except (OSError, yaml.YAMLError, TypeError, ValueError) as error:
            print(f"::error file={path}::Concurrency validation failed: {error}", file=sys.stderr)
            status = 1

    return status


if __name__ == "__main__":
    sys.exit(main())
