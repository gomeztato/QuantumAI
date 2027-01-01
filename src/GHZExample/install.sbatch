#!/bin/bash -l
#SBATCH --job-name=install_ghz
#SBATCH --partition=ilk
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=32G
#SBATCH --time=01:00:00
#SBATCH --output=install-%j.log
# Installs everything the example needs in ./env. Only needed once:
#     sbatch --wait install.sbatch
#   - CUNQA 3.2.0 with ../../patches/cunqa-memory.patch (each QPU returns its shot-by-shot outcomes)
#   - a Python environment with netQMPI 0.4.0 and mpi4py 4.1.2
set -o pipefail
here="$SLURM_SUBMIT_DIR"; env="$here/env"
fail() { echo "ERROR: $1"; exit 1; }
[ -n "$STORE" ] || fail "CUNQA needs the STORE variable"
[ -e "$env" ] && fail "$env already exists; delete it to reinstall"
mkdir -p "$env" && cd "$env" || fail "cannot create $env"
source "$here/modules.sh" || fail "the modules could not be loaded"

echo "== Downloading and patching CUNQA"
git clone -q -c advice.detachedHead=false --depth 1 --branch 3.2.0 https://github.com/CESGA-Quantum/cunqa.git src || fail "CUNQA download"
git -C src apply --whitespace=nowarn "$here/../../patches/cunqa-memory.patch" || fail "the patch does not apply"

echo "== Building CUNQA"
# CPM_USE_LOCAL_PACKAGES reuses Eigen and nlohmann_json from the modules
export CPM_SOURCE_CACHE="$env/deps"
cmake -G Ninja -S src -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$env/install" \
      -DCPM_USE_LOCAL_PACKAGES=ON >configure.log 2>&1 || fail "configuration, see env/configure.log"
cmake --build build --parallel "$SLURM_CPUS_PER_TASK" >build.log 2>&1 || fail "build, see env/build.log"
cmake --install build >install.log 2>&1 || fail "installation, see env/install.log"

echo "== Python environment"
python -m venv --system-site-packages venv || fail "venv"
source venv/bin/activate
# mpi4py is built against the MPI of the modules
MPICC="$(command -v mpicc)" pip install -q --disable-pip-version-check --no-cache-dir \
    --no-binary=mpi4py mpi4py==4.1.2 netqmpi==0.4.0 || fail "pip"

source "$here/activate.sh"
python -c "import cunqa, netqmpi, mpi4py, matplotlib; from cunqa.result import Result; assert hasattr(Result, 'memory')" || fail "final check"
rm -rf build deps       # only needed to build
echo "== INSTALLATION OK"
