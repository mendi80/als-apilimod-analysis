"""Test for apilimod reversal of a measured TDP-43 knockdown signature."""

import argparse
import csv
import gzip
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from math import isfinite, log2
from pathlib import Path
from random import Random
from statistics import mean, quantiles
from urllib.request import urlopen

from openpyxl import load_workbook

FDR = 0.05
MIN_VEHICLE_COUNT = 10
EXPRESSION_BINS = 10
NULL_DRAWS = 10_000
RANDOM_SEED = 20261206
WATCH_GENES = ("TARDBP", "STMN2", "UNC13A")

VEHICLE_COLUMNS = ("g33_d_6769_1_S33", "g34_d_6769_2_S34", "g35_d_6769_3_S35")
APILIMOD_COLUMNS = ("g4_a_6769_1_S4", "g8_a_6769_2_S8", "g12_a_6769_3_S12")


@dataclass(frozen=True)
class GeoFile:
    accession: str
    name: str
    checksum: str

    def read(self, directory: Path | None) -> bytes:
        if directory is None:
            series = f"{self.accession[:-3]}nnn"
            url = f"https://ftp.ncbi.nlm.nih.gov/geo/series/{series}/{self.accession}/suppl/{self.name}"
            print(f"Downloading {self.name} from NCBI GEO", flush=True)
            with urlopen(url, timeout=40) as response:
                downloaded: object = response.read()
            if not isinstance(downloaded, bytes):
                raise TypeError(f"Expected binary data for {self.name}")
            data = downloaded
        else:
            data = (directory / self.name).read_bytes()
        if sha256(data).hexdigest() != self.checksum:
            raise ValueError(f"Unexpected SHA-256 for {self.name}")
        return data


KNOCKDOWN = GeoFile(
    "GSE121569",
    "GSE121569_category_als_vs_control_all.csv.gz",
    "5f15553158af60e2e949bb380637c95e61e7bfe9f20399dacf3fed2d5d714fe2",
)
APILIMOD = GeoFile(
    "GSE221015",
    "GSE221015_AP_normalized_counts.xlsx",
    "76a2e9e0fc2b474f42024016a0bd210db4c1737ead19730314eb9b3aecc24ece",
)


@dataclass(frozen=True)
class KnockdownEffect:
    log2_fold_change: float
    adjusted_p: float


@dataclass(frozen=True)
class DrugCounts:
    vehicle: tuple[float, ...]
    apilimod: tuple[float, ...]

    def log2_fold_change(self, omit: int | None = None) -> float:
        vehicle = mean(
            value for index, value in enumerate(self.vehicle) if index != omit
        )
        apilimod = mean(
            value
            for index, value in enumerate(self.apilimod, start=len(self.vehicle))
            if index != omit
        )
        return log2((apilimod + 1) / (vehicle + 1))


def read_knockdown(data: bytes) -> dict[str, KnockdownEffect]:
    effects: dict[str, KnockdownEffect] = {}
    symbols: Counter[str] = Counter()
    with (
        gzip.GzipFile(fileobj=BytesIO(data)) as compressed,
        TextIOWrapper(compressed, encoding="utf-8", newline="") as source,
    ):
        for row in csv.DictReader(source):
            symbol = row["symbol"]
            symbols[symbol] += 1
            if not symbol or row["biotype"] != "protein_coding":
                continue
            if row["log2FoldChange"] == "NA" or row["padj"] == "NA":
                continue
            effect = float(row["log2FoldChange"])
            adjusted_p = float(row["padj"])
            if isfinite(effect) and effect != 0 and 0 <= adjusted_p <= 1:
                effects[symbol] = KnockdownEffect(effect, adjusted_p)
    return {
        symbol: effect for symbol, effect in effects.items() if symbols[symbol] == 1
    }


def read_count(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Expected a numeric normalized count, got {value!r}")
    if not isfinite(value) or value < 0:
        raise ValueError(f"Invalid normalized count: {value}")
    return float(value)


def read_apilimod(data: bytes) -> dict[str, DrugCounts]:
    counts: dict[str, DrugCounts] = {}
    symbols: Counter[str] = Counter()
    workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
    try:
        rows = workbook["AP"].values
        header = next(rows)
        if header != ("gene_symbol", *VEHICLE_COLUMNS, *APILIMOD_COLUMNS):
            raise ValueError("Unexpected GSE221015 worksheet columns")
        for symbol, *values in rows:
            # GEO includes numeric identifiers, date-formatted cells, and a
            # sample label row. Only unambiguous text symbols can be joined.
            if symbol is None or isinstance(symbol, (int, datetime)):
                continue
            if not isinstance(symbol, str):
                raise TypeError(f"Expected a gene symbol, got {symbol!r}")
            symbols[symbol] += 1
            vehicle = tuple(
                read_count(value) for value in values[: len(VEHICLE_COLUMNS)]
            )
            apilimod = tuple(
                read_count(value) for value in values[len(VEHICLE_COLUMNS) :]
            )
            counts[symbol] = DrugCounts(vehicle, apilimod)
    finally:
        workbook.close()
    return {symbol: values for symbol, values in counts.items() if symbols[symbol] == 1}


def reversed_direction(
    knockdown: KnockdownEffect, drug: DrugCounts, omit: int | None = None
) -> bool:
    return knockdown.log2_fold_change * drug.log2_fold_change(omit) < 0


def matched_null(
    knockdown: dict[str, KnockdownEffect],
    drug: dict[str, DrugCounts],
    eligible: list[str],
    signature: set[str],
) -> list[int]:
    # Hold fixed the counts of knockdown-up and knockdown-down genes in each
    # vehicle-expression decile. Sample only genes outside the signature.
    signature_counts: Counter[tuple[int, bool]] = Counter()
    pools: dict[tuple[int, bool], list[bool]] = defaultdict(list)
    for index, symbol in enumerate(eligible):
        stratum = (
            index * EXPRESSION_BINS // len(eligible),
            knockdown[symbol].log2_fold_change > 0,
        )
        if symbol in signature:
            signature_counts[stratum] += 1
        else:
            pools[stratum].append(reversed_direction(knockdown[symbol], drug[symbol]))
    groups = [
        (pools[stratum], size) for stratum, size in sorted(signature_counts.items())
    ]
    if any(len(pool) < size for pool, size in groups):
        raise ValueError(
            "Too few comparison genes for expression and direction matching"
        )
    rng = Random(RANDOM_SEED)
    return [
        sum(sum(rng.sample(pool, size)) for pool, size in groups)
        for _ in range(NULL_DRAWS)
    ]


def write_signature(
    path: Path,
    knockdown: dict[str, KnockdownEffect],
    drug: dict[str, DrugCounts],
    signature: set[str],
    scored: set[str],
) -> None:
    with path.open("x", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(
            (
                "gene",
                "knockdown_log2fc",
                "knockdown_padj",
                "vehicle_mean_count",
                "apilimod_log2fc",
                "reversal_status",
            )
        )
        for gene in sorted(signature):
            effect = knockdown[gene]
            counts = drug.get(gene)
            if counts is None:
                writer.writerow(
                    (
                        gene,
                        effect.log2_fold_change,
                        effect.adjusted_p,
                        "",
                        "",
                        "no_unique_drug_row",
                    )
                )
                continue
            if gene in scored:
                status = (
                    "reversed" if reversed_direction(effect, counts) else "no_reversal"
                )
            else:
                status = "below_vehicle_threshold"
            writer.writerow(
                (
                    gene,
                    effect.log2_fold_change,
                    effect.adjusted_p,
                    mean(counts.vehicle),
                    counts.log2_fold_change(),
                    status,
                )
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, help="Read original GEO files from this directory."
    )
    parser.add_argument(
        "--output", type=Path, help="Write the complete signature to a new TSV."
    )
    parser.add_argument(
        "--min-vehicle-count",
        type=int,
        default=MIN_VEHICLE_COUNT,
        help="Exclude genes with a lower mean normalized count in the vehicle samples.",
    )
    args = parser.parse_args()
    data_dir: Path | None = args.data_dir
    output: Path | None = args.output
    min_vehicle_count: int = args.min_vehicle_count
    if min_vehicle_count < 1:
        parser.error("--min-vehicle-count must be at least 1")
    knockdown = read_knockdown(KNOCKDOWN.read(data_dir))
    signature = {gene for gene, effect in knockdown.items() if effect.adjusted_p <= FDR}
    drug = read_apilimod(APILIMOD.read(data_dir))
    vehicle_means = {gene: mean(counts.vehicle) for gene, counts in drug.items()}
    eligible = sorted(
        (
            gene
            for gene in knockdown.keys() & drug.keys()
            if vehicle_means[gene] >= min_vehicle_count
        ),
        key=lambda gene: (vehicle_means[gene], gene),
    )
    scored = signature.intersection(eligible)
    if not scored:
        raise ValueError("No signature genes met the measurement criteria")
    observed = sum(reversed_direction(knockdown[gene], drug[gene]) for gene in scored)
    null = matched_null(knockdown, drug, eligible, signature)
    null_rates = [value / len(scored) for value in null]
    interval = quantiles(null_rates, n=40, method="inclusive")
    tail = (1 + sum(value >= observed for value in null)) / (len(null) + 1)

    print(f"Signature: {len(signature)} unique protein-coding genes at FDR <= {FDR:g}.")
    print(
        f"Matched universe: {len(eligible)} genes, minimum vehicle mean {min_vehicle_count}."
    )
    print(
        f"Scored: {len(scored)}/{len(signature)}. Reversed: {observed}/{len(scored)} ({observed / len(scored):.1%})."
    )
    for kd_up in (True, False):
        genes = [
            gene for gene in scored if (knockdown[gene].log2_fold_change > 0) == kd_up
        ]
        count = sum(reversed_direction(knockdown[gene], drug[gene]) for gene in genes)
        print(
            f"  Knockdown {'up' if kd_up else 'down'}: {count}/{len(genes)} reversed."
        )
    print(
        f"Matched random sets: mean {mean(null_rates):.1%}, central 95% {interval[0]:.1%} to {interval[-1]:.1%}."
    )
    print(
        f"One-sided matched gene-set tail fraction: {tail:.4g} ({NULL_DRAWS:,} draws)."
    )
    omitted_rates = [
        sum(reversed_direction(knockdown[gene], drug[gene], omit) for gene in scored)
        / len(scored)
        for omit in range(len(VEHICLE_COLUMNS) + len(APILIMOD_COLUMNS))
    ]
    print(
        f"Leave-one-sample-out reversal: {min(omitted_rates):.1%} to {max(omitted_rates):.1%}."
    )
    print("Gene-level watch list (knockdown log2FC, apilimod log2FC):")
    for gene in WATCH_GENES:
        effect = knockdown.get(gene)
        counts = drug.get(gene)
        kd_text = (
            f"{effect.log2_fold_change:+.3f}" if effect is not None else "unavailable"
        )
        drug_text = (
            f"{counts.log2_fold_change():+.3f}" if counts is not None else "unavailable"
        )
        print(
            f"  {gene}: {kd_text}, {drug_text}; scored in signature: {gene in scored}"
        )
    if output is not None:
        write_signature(output, knockdown, drug, signature, scored)
        print(f"Signature results: {output}")


if __name__ == "__main__":
    main()
