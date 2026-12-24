param(
    [ValidateSet('setup', 'doctor', 'build', 'run', 'test', 'ui-test', 'editor-test', 'update-test', 'agent-test', 'core-test', 'm1-test', 'm2-test', 'm3-test', 'm32-test', 'm33-test', 'm34-test', 'm35-test', 'm36-test', 'online-test', 'blockly-setup', 'debug-test', 'release', 'installer', 'help')]
    [string]$Command = 'run'
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed (exit $LASTEXITCODE)." }
}

function Require-Cargo {
    if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
        throw 'Cargo missing. Complete Rust installation; UI can still run with dev.cmd run.'
    }
    if (-not $env:RUSTUP_TOOLCHAIN -and -not (Get-Command link.exe -ErrorAction SilentlyContinue)) {
        $toolchains = & rustup toolchain list
        if ($toolchains -match 'stable-x86_64-pc-windows-gnu' -and (Get-Command gcc -ErrorAction SilentlyContinue)) {
            $env:RUSTUP_TOOLCHAIN = 'stable-x86_64-pc-windows-gnu'
        }
    }
}

function Test-UI {
    param([string]$Flag)
    $previousPlatform = $env:QT_QPA_PLATFORM
    try {
        $env:QT_QPA_PLATFORM = 'offscreen'
        Invoke-Checked $python @('run.py', $Flag)
    } finally {
        $env:QT_QPA_PLATFORM = $previousPlatform
    }
}

try {
    if ($Command -eq 'help') {
        Write-Host @'
MagIDE M3 - PySide6 + Rust
  dev.cmd setup       Create .venv and install PySide6 (first time needs Internet)
  dev.cmd doctor      Check Python, PySide6 and optional Rust
  dev.cmd run         Launch Python UI; no C++/Qt SDK build needed
  dev.cmd build       Build the Rust core only
  dev.cmd ui-test     UI smoke: editor/save/open/panels (Rust not required)
  dev.cmd editor-test Editor, templates, settings, autosave and recovery (Rust not required)
  dev.cmd update-test GitHub release validation, download and updater checks (offline)
  dev.cmd core-test   Rust unit tests
  dev.cmd debug-test  Real Python + C++ debugger checks (GCC/GDB required)
  dev.cmd m1-test     Runner + debugger integration checks (built Rust core required)
  dev.cmd m2-test     Offline JSON/Markdown/judge integration (built M2 core required)
  dev.cmd m3-test     Teacher editor, NoCode/file generation and exports (built M3 core required)
  dev.cmd m32-test    Structured recipes, validator and compact generator UI (core 0.5.0 required)
  dev.cmd m33-test    Variable declarations, references and Input line placement
  dev.cmd m34-test    Exact math limits, variable bounds and handwritten Input templates
  dev.cmd m35-test    Test selection, filtered deletion and draft persistence
  dev.cmd m36-test    Offline Blockly UI, compiler/runtime and real author pipeline
  dev.cmd online-test UniEdu window, clipboard, sessions and real local web form tests
  dev.cmd agent-test  Gam skins, animation, AI HTTP streams, teams, context and editor integration
  dev.cmd blockly-setup Verify pinned local Blockly assets (no network required)
  dev.cmd test        UI/editor + Rust build/tests + M1/M2/M3 integration
  dev.cmd release     Build Rust Release and package Python UI with PyInstaller
  dev.cmd installer   Build a Windows setup EXE from dist/MagIDE (requires Inno Setup)

You can also install requirements.txt and run: python run.py
'@
        exit 0
    }
    $localConfig = Join-Path $projectRoot 'dev.local.ps1'
    if (Test-Path -LiteralPath $localConfig) { . $localConfig }
    $cargoBin = $env:MAGIDE_CARGO_BIN
    if (-not $cargoBin) { $cargoBin = Join-Path $env:USERPROFILE '.cargo/bin' }
    if (Test-Path -LiteralPath $cargoBin) { $env:PATH = "$cargoBin;$env:PATH" }
    $env:CARGO_TARGET_DIR = Join-Path $projectRoot 'target'
    $basePython = if ($env:MAGIDE_PYTHON) { $env:MAGIDE_PYTHON } else { 'python' }
    $venvPython = Join-Path $projectRoot '.venv/Scripts/python.exe'
    if ($Command -eq 'setup') {
        if (-not (Test-Path -LiteralPath $venvPython)) { Invoke-Checked $basePython @('-m', 'venv', '.venv') }
        Invoke-Checked $venvPython @('-m', 'pip', 'install', '-r', 'requirements.txt')
        Invoke-Checked $venvPython @('scripts/vendor_blockly.py')
        Write-Host 'Ready. Run: dev.cmd run'
        exit 0
    }
    $python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { $basePython }
    if ($Command -eq 'build' -or $Command -eq 'core-test') {
        Require-Cargo
        $cargoCommand = if ($Command -eq 'build') { 'build' } else { 'test' }
        Invoke-Checked cargo @($cargoCommand, '--manifest-path', (Join-Path $projectRoot 'Cargo.toml'))
        exit 0
    }
    Invoke-Checked $python @('scripts/doctor.py')
    switch ($Command) {
        'doctor' {
            if (Get-Command cargo -ErrorAction SilentlyContinue) { Invoke-Checked cargo @('--version') }
            else { Write-Host '[INFO] Rust missing; run UI first, build core later.' }
            if (Test-Path -LiteralPath 'target/debug/magide-core.exe') { Write-Host '[OK] Debug core found' }
            else { Write-Host '[INFO] Core not built. Run dev.cmd build when Rust is ready.' }
        }
        'run' { Invoke-Checked $python @('-X', 'faulthandler', 'run.py') }
        'ui-test' { Test-UI '--ui-smoke' }
        'editor-test' { Invoke-Checked $python @('scripts/test_editor.py') }
        'update-test' { Invoke-Checked $python @('scripts/test_updates.py') }
        'installer' { Invoke-Checked $python @('scripts/build_installer.py') }
        'debug-test' { Invoke-Checked $python @('scripts/test_m1.py', '--workers-only') }
        'm1-test' { Invoke-Checked $python @('scripts/test_m1.py') }
        'm2-test' { Invoke-Checked $python @('scripts/test_m2.py') }
        'm3-test' { Invoke-Checked $python @('scripts/test_m3.py') }
        'm32-test' { Invoke-Checked $python @('scripts/test_m32.py') }
        'm33-test' { Invoke-Checked $python @('scripts/test_m33.py') }
        'm34-test' { Invoke-Checked $python @('scripts/test_m34.py') }
        'm35-test' { Invoke-Checked $python @('scripts/test_m35.py') }
        'm36-test' { Invoke-Checked $python @('scripts/test_m36.py') }
        'online-test' { Invoke-Checked $python @('scripts/test_online.py') }
        'agent-test' { Invoke-Checked $python @('scripts/test_agent.py'); Invoke-Checked $python @('scripts/test_agent_brain.py') }
        'blockly-setup' { Invoke-Checked $python @('scripts/vendor_blockly.py') }
        'test' {
            Test-UI '--ui-smoke'
            Invoke-Checked $python @('scripts/test_editor.py')
            Invoke-Checked $python @('scripts/test_updates.py')
            Require-Cargo
            Invoke-Checked cargo @('test')
            Invoke-Checked cargo @('build')
            Test-UI '--smoke-test'
            Invoke-Checked $python @('scripts/test_m1.py')
            Invoke-Checked $python @('scripts/test_m2.py')
            Invoke-Checked $python @('scripts/test_m3.py')
            Invoke-Checked $python @('scripts/test_m32.py')
            Invoke-Checked $python @('scripts/test_m33.py')
            Invoke-Checked $python @('scripts/test_m34.py')
            Invoke-Checked $python @('scripts/test_m35.py')
            Invoke-Checked $python @('scripts/test_m36.py')
            Invoke-Checked $python @('scripts/test_online.py')
            Invoke-Checked $python @('scripts/test_agent.py')
            Invoke-Checked $python @('scripts/test_agent_brain.py')
        }
        'release' {
            Require-Cargo
            Invoke-Checked cargo @('build', '--release')
            if (-not (Test-Path -LiteralPath $venvPython)) { Invoke-Checked $basePython @('-m', 'venv', '.venv') }
            Invoke-Checked $venvPython @('-m', 'pip', 'install', '-r', 'requirements-build.txt')
            Invoke-Checked $venvPython @('scripts/build_embedded_python.py')
            Invoke-Checked $venvPython @('scripts/build_portable.py')
            Write-Host 'Portable: dist/MagIDE/MagIDE.exe (ship the whole folder).'
        }
    }
    exit 0
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'For Python/PySide6 problems, run dev.cmd setup, then dev.cmd run.'
    exit 1
}
