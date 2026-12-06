# Apilimod and the TDP-43 knockdown signature

The analysis uses measured RNA from two independent studies. GSE121569 supplies the published TDP-43 knockdown-versus-control DESeq2 results in human stem-cell-derived motor neurons. GSE221015 supplies normalized counts for three apilimod and three vehicle samples from one `C9ORF72` ALS/FTD donor line. The script checks both source files against their recorded SHA-256 hashes. It defines the signature using only the knockdown study and runs without CellGemma. [GSE121569](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE121569) · [GSE221015](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE221015) · [Companion apilimod study](https://pmc.ncbi.nlm.nih.gov/articles/PMC10062012/)

The signature includes 815 unique protein-coding symbols with a nonzero knockdown effect and an adjusted p-value of at most 0.05. The cross-study join uses unique text gene symbols. Numeric and date-formatted IDs in the drug workbook are excluded. The primary analysis keeps genes with a mean vehicle count of at least 10. A reversal means that the treated and vehicle means differ in the opposite direction to the knockdown result. Drug effect sizes use the log₂ of the ratio of the group means after adding one to each mean. Among genes outside the signature, the script draws 10,000 comparison sets matched by vehicle-expression decile and knockdown direction.

| Minimum mean vehicle count | Scored genes | Reversed | Expected for matched genes | Exact upper-tail probability for matched gene sets |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 749 | 428 (57.1%) | 55.6% | 0.1424 |
| **10** | **662** | **393 (59.4%)** | **56.5%** | **0.0282** |
| 20 | 609 | 366 (60.1%) | 57.3% | 0.0345 |

The primary result is about **2.9 percentage points above the matched expectation**. The simulation gave a central 95% range of 53.6%–59.4% and an upper-tail fraction of 0.0272. An independent exact calculation using the hypergeometric distribution in each expression and direction group confirmed the result. At the primary cutoff, apilimod reversed 324 of 386 knockdown-down genes and 69 of 276 knockdown-up genes. The primary reversal rate ranged from 57.6% to 60.6% when each drug or vehicle sample was left out once. The gene-set comparison is descriptive because RNA responses can be correlated across genes. The weaker result at the lower cutoff and the single donor line limit the evidence for a broad reversal.

| Gene | TDP-43 knockdown log₂ fold change | Apilimod log₂ fold change | In scored signature |
| --- | ---: | ---: | --- |
| `TARDBP` | −1.236 | +0.218 | Yes |
| `STMN2` | −1.097 | +0.230 | Yes |
| `UNC13A` | −0.158 | +0.501 | No (knockdown adjusted p = 0.283) |

These are total gene-level RNA measurements. The drug dataset compares treated and vehicle samples from the same donor line. Isoform recovery, distance from a healthy expression profile, cell function, and replication across donors require separate evidence. The published apilimod study measured some of these outcomes in its own experiments. [Apilimod study](https://pmc.ncbi.nlm.nih.gov/articles/PMC10062012/)

See the [setup instructions](../../README.md#reproduce-the-analysis). Run from the repository root. The script downloads the original GEO files by default. Pass `--data-dir` to use local copies, `--output` with a new TSV path to save all signature rows, or `--min-vehicle-count` to change the expression cutoff. The recorded per-gene results are in [als_003_apilimod_signature.tsv](als_003_apilimod_signature.tsv).

```sh
python analysis/analyze_apilimod.py
```
