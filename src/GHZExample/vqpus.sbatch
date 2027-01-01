#!/bin/bash
#SBATCH --job-name=vqpus_4x4
#SBATCH --partition=ilk
#SBATCH --nodes=4
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=3
#SBATCH --mem=6G
#SBATCH --time=00:20:00
#SBATCH --output=logs/vqpus-%j.log
# 4 virtual QPUs, one per node, and the shared simulator that runs them together.
# Equivalent to 'qraise --quantum_comm --co-located', with an allocation in which
# the simulator fits when there is a single QPU per node.
# Submitted by launch_qpus.sh: sbatch vqpus.sbatch FAMILY SIMULATOR BACKEND
family="$1"; simulator="$2"; backend="$3"
unset SLURM_MEM_PER_CPU SLURM_MEM_PER_NODE SLURM_CPUS_PER_TASK SLURM_CPU_BIND_LIST SLURM_CPU_BIND
root="$(dirname "$(dirname "$(command -v setup_qpus)")")"

srun --exact -N 4 -n 4 --ntasks-per-node=1 -c 1 --mem=1G --task-epilog="$root/bin/epilog.sh" \
    setup_qpus co_located qc "$family" "$simulator" "$backend" &
srun --exact -N 1 -n 1 -c 2 --mem=4G setup_executor "$simulator" 4 &
wait -n
echo "A component has finished (code $?): closing the allocation"
