# Activates the environment created by install.sbatch:  source activate.sh
_ghz_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
module unload cunqa 2>/dev/null
source "$_ghz_dir/modules.sh"
source "$_ghz_dir/env/venv/bin/activate"
export PATH="$_ghz_dir/env/install/bin:$PATH"
export LD_LIBRARY_PATH="$_ghz_dir/env/install/lib64:$LD_LIBRARY_PATH"
export PYTHONPATH="$_ghz_dir:$_ghz_dir/env/install:$PYTHONPATH"
export OMPI_MCA_coll_hcoll_enable=0     # silences hcoll warnings
unset _ghz_dir
