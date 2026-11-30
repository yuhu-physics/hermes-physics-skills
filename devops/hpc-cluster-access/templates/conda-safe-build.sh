#!/bin/bash
# Template: Conda-safe build script for HPC clusters
# Copy and modify for your specific software
# Key: deactivates conda, purges modules, uses controlled parallelism

set -e

# === CONFIGURATION ===
INSTALL_DIR="/path/to/install"
SRC_DIR="/path/to/source"
BUILD_DIR="/path/to/build"
NPROC=8  # Keep low to avoid pipe errors with builtins

# === ENVIRONMENT CLEANUP ===
# Deactivate conda (critical if .bashrc auto-activates it)
conda deactivate 2>/dev/null || true
unset CONDA_PREFIX CONDA_DEFAULT_ENV CONDA_PROMPT_MODIFIER

# Restore Cray PE system defaults (NERSC Perlmutter only)
# Without this, <filesystem> header and SYSTEM_TYPE_unix won't be found
source /opt/cray/pe/cpe/25.09/restore_lmod_system_defaults.sh 2>/dev/null || true

# Start with clean modules
module purge
module load cmake/3.30.2
module load gcc-native/14  # or your compiler
# module load python/3.11-24.1.0  # uncomment if building PyROOT

# Set make parallelism globally (for sub-makes too)
export MAKEFLAGS="-j${NPROC}"

# === BUILD ===
mkdir -p "${BUILD_DIR}" "${INSTALL_DIR}"

cd "${BUILD_DIR}"
# Add your cmake options to the command below (keep the trailing backslashes;
# a comment line after a backslash continuation silently ends the command)
cmake "${SRC_DIR}" \
    -DCMAKE_INSTALL_PREFIX="${INSTALL_DIR}" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_STANDARD=17

echo "Building with -j${NPROC}..."
make -j${NPROC}

echo "Installing..."
make install

echo "Done. Installed to ${INSTALL_DIR}"
