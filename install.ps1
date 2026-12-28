& {
    $ErrorActionPreference = "Stop"
    $ProgressPreference = "SilentlyContinue"
    $temporaryDir = Join-Path ([System.IO.Path]::GetTempPath()) ([System.Guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $temporaryDir | Out-Null
    try {
        $archive = Join-Path $temporaryDir "source.zip"
        Invoke-WebRequest -UseBasicParsing -Uri "https://codeload.github.com/Nirbhik-Acharya-official/reel-workbench/zip/refs/heads/main" -OutFile $archive
        Expand-Archive -LiteralPath $archive -DestinationPath $temporaryDir
        $installer = Join-Path $temporaryDir "reel-workbench-main\install.py"
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            & uv run --no-project --python 3.12 $installer
        } elseif (Get-Command py -ErrorAction SilentlyContinue) {
            & py -3 $installer
        } else {
            $archive = Join-Path $temporaryDir "uv.zip"
            $arch = "x86_64"
            $sha = "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"
            if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") {
                $arch = "aarch64"
                $sha = "8499027486706f43a068b484e8ff22cc2eafe84d9207da46de848832544ff404"
            }
            Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-$arch-pc-windows-msvc.zip" -OutFile $archive
            if ((Get-FileHash -Path $archive -Algorithm SHA256).Hash -ne $sha) { throw "uv checksum mismatch." }
            Expand-Archive -LiteralPath $archive -DestinationPath $temporaryDir
            & (Join-Path $temporaryDir "uv.exe") run --no-project --python 3.12 $installer
        }
        if ($LASTEXITCODE -ne 0) { throw "Reel Workbench installation failed." }
        $env:Path = "$env:LOCALAPPDATA\ReelWorkbench\bin;$env:Path"
    } finally {
        Remove-Item -Recurse -Force -LiteralPath $temporaryDir
    }
}
