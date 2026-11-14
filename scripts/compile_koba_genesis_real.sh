#!/usr/bin/env bash
set -euo pipefail

: "${KOBA_RUST_DLL_DIR:?Set KOBA_RUST_DLL_DIR to the server managed assemblies directory}"

required=(
  Assembly-CSharp.dll
  Oxide.Core.dll
  Oxide.CSharp.dll
  Oxide.Rust.dll
  Newtonsoft.Json.dll
  UnityEngine.dll
  UnityEngine.CoreModule.dll
  Facepunch.UnityEngine.dll
  Facepunch.System.dll
  Rust.Data.dll
)

for dll in "${required[@]}"; do
  if [[ ! -f "${KOBA_RUST_DLL_DIR}/${dll}" ]]; then
    echo "missing target assembly: ${KOBA_RUST_DLL_DIR}/${dll}" >&2
    exit 2
  fi
done

dotnet build plugin/compile/KobaGenesisAgent.Real.csproj \
  -p:KobaRustDllDir="${KOBA_RUST_DLL_DIR}" \
  -v:minimal \
  --nologo

echo "target-server compile complete; run the staging smoke test before deployment"
