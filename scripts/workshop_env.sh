# Source this file in every new terminal:
#
#     source scripts/workshop_env.sh
#
# It finds the workshop folder, activates Python, chooses the scheduler (real Slurm
# when present, otherwise the local sandbox stand-in) and sets $SCRATCH.
# It only changes variables in the shell that sources it.

_src="${BASH_SOURCE[0]:-$0}"          # bash and zsh
export WORKSHOP_ROOT="$(cd "$(dirname "$_src")/.." && pwd)"
unset _src

# 1. Python: the workshop cluster image ships a ready-made environment;
#    on a laptop, Episode 0 creates one in .venv.
if [ -f /opt/conda/bin/activate ] && [ -d /opt/conda/envs/hpc-agents ]; then
  . /opt/conda/bin/activate hpc-agents
elif [ -f "$WORKSHOP_ROOT/.venv/bin/activate" ]; then
  . "$WORKSHOP_ROOT/.venv/bin/activate"
fi

# 2. Scheduler: real Slurm wins; without it, put the sandbox commands on PATH.
_sandbox_bin="$WORKSHOP_ROOT/hpc_sandbox/bin"
_sbatch="$(command -v sbatch 2>/dev/null || true)"
if [ -n "$_sbatch" ] && [ "$_sbatch" != "$_sandbox_bin/sbatch" ]; then
  export HPC_MODE="slurm"
  export SCRATCH="${SCRATCH:-/scratch/$(id -un)}"
else
  export HPC_MODE="sandbox"
  case ":$PATH:" in
    *":$_sandbox_bin:"*) ;;
    *) export PATH="$_sandbox_bin:$PATH" ;;
  esac
  export SCRATCH="${SCRATCH:-${TMPDIR:-/tmp}/hpc_sandbox_$(id -un)/scratch}"
fi
unset _sandbox_bin _sbatch

# 3. Scratch: data, logs and results live here, never in $HOME.
if ! mkdir -p "$SCRATCH/logs" 2>/dev/null; then
  echo "!! $SCRATCH is not writable. Falling back to \$HOME/scratch; tell a helper." >&2
  export SCRATCH="$HOME/scratch"
  mkdir -p "$SCRATCH/logs"
fi

echo "Workshop root : $WORKSHOP_ROOT"
echo "Scheduler     : $HPC_MODE ($(command -v sbatch))"
echo "Python        : $(command -v python3) ($(python3 --version 2>&1))"
echo "SCRATCH       : $SCRATCH"
