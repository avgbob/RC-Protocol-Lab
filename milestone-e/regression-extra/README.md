# Extra checks for the combined regression

`takeover/combined_regression.sh --extra-checks milestone-e/regression-extra` runs every `.sh` file here once, each with its own log. They start existing suites that the script's own list lacks; they hold no test of their own.

- `bench_script.sh` needs the variable `BENCH_CHECKS`, the program in the private folder that runs the bench script offline. Without it that check fails.
- `bench_package.sh` tests `dist/RC-Protocol-Lab-GUI-review.zip` of the commit, so the ZIP has to be built from the same commit's files.
- The page checks need Playwright and Chromium.
