# Optional R setup for genomic prediction (Phase 5 cross-checks).
# Run once:  Rscript r/install_packages.R
pkgs <- c("rrBLUP", "sommer", "BGLR", "data.table", "arrow")
missing <- setdiff(pkgs, rownames(installed.packages()))
if (length(missing)) install.packages(missing, repos = "https://cloud.r-project.org")
invisible(lapply(pkgs, library, character.only = TRUE))
message("R genomic prediction packages ready: ", paste(pkgs, collapse = ", "))
