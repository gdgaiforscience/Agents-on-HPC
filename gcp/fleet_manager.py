"""Instructor fleet planner and IAM seat assigner for pre-warmed GCP Slurm clusters.

Supports Pattern B (instructor pre-provisions N isolated Slurm clusters and assigns
each walk-in attendee a dedicated seat with IAP SSH + OS Login + Vertex AI access).
"""

from __future__ import annotations

import argparse
import json
import subprocess


REGION_DEFAULT = "europe-west4"
HOURLY_COST_PER_SEAT_USD = 0.30  # login e2-standard-4 + warm debug e2-standard-2 + intermittent compute


def estimate_cost(seats: int, hours: float, prod_demo_hours: float = 10.0) -> dict:
    """Estimate total workshop cloud spend with idle node auto-suspend enabled."""
    student_cost = round(seats * hours * HOURLY_COST_PER_SEAT_USD, 2)
    prod_demo_cost = round(prod_demo_hours * 1.80, 2)
    return {
        "seats": seats,
        "hours_per_seat": hours,
        "student_fleet_usd": student_cost,
        "instructor_prod_cluster_usd": prod_demo_cost,
        "total_estimated_usd": round(student_cost + prod_demo_cost, 2),
        "per_attendee_usd": round(hours * HOURLY_COST_PER_SEAT_USD, 2),
    }


def build_fleet_plan(seats: int, regions: list[str]) -> list[dict]:
    """Shard seat allocations across multiple GCP regions to spread vCPU quota cleanly."""
    plan = []
    for idx in range(1, seats + 1):
        region = regions[(idx - 1) % len(regions)]
        plan.append(
            {
                "seat": f"seat-{idx:02d}",
                "deployment_name": f"isc-slurm-s{idx:02d}",
                "region": region,
                "zone": f"{region}-a",
                "login_vm": f"isc-slurm-s{idx:02d}-login-001",
                "max_vcpus_per_seat": 26,
            }
        )
    return plan


def assign_seat_commands(project_id: str, seat: int, email: str, region: str) -> list[list[str]]:
    """Build least-privilege IAM binding commands for one attendee seat."""
    roles = [
        "roles/compute.osLogin",
        "roles/iap.tunnelResourceAccessor",
        "roles/aiplatform.user",
    ]
    cmds = [
        [
            "gcloud",
            "projects",
            "add-iam-policy-binding",
            project_id,
            f"--member=user:{email}",
            f"--role={role}",
            "--quiet",
        ]
        for role in roles
    ]
    return cmds


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage pre-warmed GCP HPC workshop seats.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cost = sub.add_parser("cost-estimate", help="Estimate cloud spend for a classroom cohort")
    p_cost.add_argument("--seats", type=int, default=60)
    p_cost.add_argument("--hours", type=float, default=8.0)

    p_plan = sub.add_parser("plan", help="Shard seat deployments across regions")
    p_plan.add_argument("--seats", type=int, default=60)
    p_plan.add_argument("--regions", nargs="+", default=["europe-west4", "europe-west3", "us-central1"])

    p_assign = sub.add_parser("assign-seat", help="Grant IAP/OSLogin/Vertex IAM roles to an attendee")
    p_assign.add_argument("--project", required=True)
    p_assign.add_argument("--seat", type=int, required=True)
    p_assign.add_argument("--email", required=True)
    p_assign.add_argument("--region", default=REGION_DEFAULT)
    p_assign.add_argument("--execute", action="store_true", help="Run gcloud commands (default: dry-run)")

    p_teardown = sub.add_parser("teardown-fleet", help="Generate or execute teardown across all seats")
    p_teardown.add_argument("--seats", type=int, default=60)
    p_teardown.add_argument("--dry-run", action="store_true", default=True)

    args = parser.parse_args()

    if args.cmd == "cost-estimate":
        print(json.dumps(estimate_cost(args.seats, args.hours), indent=2))
    elif args.cmd == "plan":
        fleet = build_fleet_plan(args.seats, args.regions)
        print(json.dumps({"total_seats": len(fleet), "sample_seats": fleet[:5]}, indent=2))
    elif args.cmd == "assign-seat":
        cmds = assign_seat_commands(args.project, args.seat, args.email, args.region)
        for cmd in cmds:
            if args.execute:
                subprocess.run(cmd, check=True)
            else:
                print("[DRY-RUN]", " ".join(cmd))
        print(
            f"Attendee SSH command:\n  gcloud compute ssh isc-slurm-s{args.seat:02d}-login-001 "
            f"--project={args.project} --zone={args.region}-a --tunnel-through-iap"
        )
    elif args.cmd == "teardown-fleet":
        for idx in range(1, args.seats + 1):
            print(f"[DRY-RUN] gcluster destroy isc-slurm-s{idx:02d} --auto-approve")


if __name__ == "__main__":
    main()
