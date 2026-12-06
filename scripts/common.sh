# Shared arguments of the experiment scripts (source me).
D=data/ECE_253_Project_pictures_files
DATA=(--csv "$D/meta.csv" --images "$D/images" --pdfs "$D/pdfs" --gt "$D/gt"
      --p0 results/stage1-baseline/p0_results.json)
export PYTHONPATH=src
PY=.venv/bin/python
export OMP_THREAD_LIMIT=1  # one Tesseract thread per worker; workers run in parallel
# one thread per worker process for numeric libraries too (workers already run in parallel)
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
