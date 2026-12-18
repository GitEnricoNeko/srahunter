#!/usr/bin/env python3
import argparse
import os
import subprocess
import sys

import pandas as pd
import psutil
import pyfiglet


default_dir = os.path.join(os.getcwd(), "tmp_srahunter")
processed_file_path = os.path.join(default_dir, "processed_sra_ids.txt")


def print_ascii_art():
    """Print the SRAhunter banner."""
    print(pyfiglet.figlet_format("srahunter"))


def load_processed_ids():
    """Load accessions that were converted successfully."""
    if os.path.isfile(processed_file_path):
        with open(processed_file_path, encoding="utf-8") as file:
            return {line.strip() for line in file}
    return set()


def save_processed_id(sra_id):
    """Record an accession after successful FASTQ conversion."""
    with open(processed_file_path, "a", encoding="utf-8") as file:
        file.write(f"{sra_id}\n")


def main(args):
    """Download SRA runs and convert them to FASTQ."""
    print(f"Downloading with list: {args.list}")
    print(f"Number of threads: {args.t}")
    print(f"Download path: {args.path}")
    print(f"Max size: {args.maxsize}")
    print(f"Output directory: {args.outdir}")

    if not os.path.isfile(args.list):
        print(f"Error: The specified file '{args.list}' does not exist.", file=sys.stderr)
        sys.exit(1)

    if args.t < 1:
        print("Error: Number of threads must be at least 1.", file=sys.stderr)
        sys.exit(1)

    try:
        sra_numbers = pd.read_table(
            args.list, header=None, names=["sra_id"], dtype=str
        )
    except pd.errors.EmptyDataError:
        print("Error: The accession list is empty.", file=sys.stderr)
        sys.exit(1)

    accessions = sra_numbers["sra_id"].dropna().str.strip()
    accessions = accessions[
        accessions.str.fullmatch(r"(?:SRR|ERR|DRR)[0-9]+")
    ]

    if accessions.empty:
        print("Error: No valid run accessions found in the input list.", file=sys.stderr)
        sys.exit(1)

    try:
        os.makedirs(args.path, exist_ok=True)
        os.makedirs(args.outdir, exist_ok=True)
        os.makedirs(default_dir, exist_ok=True)
        available_space_gb = psutil.disk_usage(args.path).free / (1024 ** 3)
    except OSError as error:
        print(f"Error preparing download directories: {error}", file=sys.stderr)
        sys.exit(1)

    minimum_space_gb = 20
    if available_space_gb < minimum_space_gb:
        print(
            f"Error: Less than {minimum_space_gb} GiB free in '{args.path}'.",
            file=sys.stderr,
        )
        sys.exit(1)

    processed_ids = load_processed_ids()

    for sra_id in accessions:
        if sra_id in processed_ids:
            print(f"Skipping already processed SRA ID: {sra_id}")
            continue

        run_dir = os.path.join(args.path, sra_id)
        print(f"Currently downloading: {sra_id}", flush=True)

        prefetch = subprocess.run([
            "prefetch",
            "-p",
            "-X", str(args.maxsize),
            "-O", run_dir,
            sra_id,
        ])
        if prefetch.returncode != 0:
            print(
                f"Prefetch failed for {sra_id} (exit code {prefetch.returncode}).",
                file=sys.stderr,
            )
            continue

        # Prefetch can create an additional accession directory under run_dir.
        sra_name = f"{sra_id}.sra"
        sra_file_path = os.path.join(run_dir, sra_id, sra_name)
        if not os.path.isfile(sra_file_path):
            sra_file_path = os.path.join(run_dir, sra_name)

        if not os.path.isfile(sra_file_path):
            print(
                f"Error: Could not find {sra_name} in '{run_dir}' "
                f"or '{os.path.join(run_dir, sra_id)}'.",
                file=sys.stderr,
            )
            continue

        print(f"Generating FASTQ for {sra_id} from {sra_file_path}", flush=True)
        fasterq = subprocess.run([
            "fasterq-dump",
            "--skip-technical",
            "-p",
            "-e", str(args.t),
            "--outdir", args.outdir,
            sra_file_path,
        ])
        if fasterq.returncode != 0:
            print(
                f"fasterq-dump failed for {sra_id} (exit code {fasterq.returncode}).",
                file=sys.stderr,
            )
            continue

        save_processed_id(sra_id)
        processed_ids.add(sra_id)
        print(f"Processing {sra_id} completed successfully.")

        if os.path.isfile(sra_file_path):
            os.remove(sra_file_path)
            print(f"Removed .sra file for: {sra_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Download SRA runs and convert them to FASTQ."
    )
    parser.add_argument("--list", "-i", required=True, help="Accession list file")
    parser.add_argument("-t", type=int, default=6, help="Number of threads (default: 6)")
    parser.add_argument(
        "--download-path", "--path", "-p",
        dest="path", default=default_dir,
        help="Directory for SRA downloads (default: ./tmp_srahunter)",
    )
    parser.add_argument(
        "--max-size", "--maxsize", "-ms",
        dest="maxsize", default="50G",
        help="Maximum size per download (default: 50G)",
    )
    parser.add_argument(
        "--output-dir", "--outdir", "-o",
        dest="outdir", default=os.getcwd(),
        help="FASTQ output directory (default: current directory)",
    )
    main(parser.parse_args())
