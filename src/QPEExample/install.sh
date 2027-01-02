#!/bin/bash
# Gets netQMPI 0.4.0 and adds the operations that this example needs. Only needed once:
#     ./install.sh
# CUNQA and the rest of the environment are those of GHZExample, which must be installed before.
here="$(cd "$(dirname "$0")" && pwd)"; cd "$here" || exit 1
fail() { echo "ERROR: $1"; exit 1; }
[ -d ../GHZExample/env/install ] || fail "install GHZExample first: cd ../GHZExample && sbatch --wait install.sbatch"
[ -e netqmpi ] && fail "netqmpi already exists; delete it to reinstall"
git clone -q -c advice.detachedHead=false --depth 1 --branch v0.4.0 https://github.com/NetQIR/netqmpi.git netqmpi || fail "download of netQMPI"
git -C netqmpi apply --whitespace=nowarn "$here/../../patches/netqmpi-classical.patch" || fail "the patch does not apply"
echo "INSTALLATION OK"
