# Installe le projet : cree .venv, installe requirements.txt, lance les tests.
# Usage : powershell -ExecutionPolicy Bypass -File .\setup.ps1
# (Texte sans accents : Windows PowerShell 5.1 les affiche mal.)

$version = "3.13"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
Set-Location $PSScriptRoot

function Test-Version($commande, $options) {
    if (-not (Get-Command $commande -ErrorAction SilentlyContinue)) { return $false }
    $trouvee = & $commande @options -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    return ($LASTEXITCODE -eq 0 -and "$trouvee".Trim() -eq $version)
}

function Stop-SiErreur($message) {
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ECHEC : $message" -ForegroundColor Red
        exit 1
    }
}

if (Test-Path $python) {
    if (-not (Test-Version $python @())) {
        Write-Host "ECHEC : .venv n'utilise pas Python $version. Supprime le dossier .venv, puis relance." -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "1/3 Creation de l'environnement .venv"
    if (Test-Version "py" @("-$version")) {
        & py "-$version" -m venv .venv
    } elseif (Test-Version "python" @()) {
        & python -m venv .venv
    } else {
        Write-Host "ECHEC : Python $version est introuvable." -ForegroundColor Red
        Write-Host "Installe-le avec : winget install --id Python.Python.$version -e"
        Write-Host "Puis ouvre un nouveau terminal et relance cette commande."
        exit 1
    }
    Stop-SiErreur "creation de .venv"
}

Write-Host "2/3 Installation des bibliotheques"
& $python -m pip install --disable-pip-version-check -r requirements.txt
Stop-SiErreur "installation des bibliotheques"

Write-Host "3/3 Verification"
& $python -m pytest
Stop-SiErreur "tests"

Write-Host "Installation reussie." -ForegroundColor Green
