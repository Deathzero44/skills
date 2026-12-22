param(
    [string]$OutputPath
)

$ErrorActionPreference = 'Stop'

if ([Threading.Thread]::CurrentThread.GetApartmentState() -ne [Threading.ApartmentState]::STA) {
    throw 'Run this script with Windows PowerShell in STA mode.'
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$image = [System.Windows.Forms.Clipboard]::GetImage()
if ($null -eq $image) {
    throw 'No image data is available on the Windows clipboard.'
}

if ([string]::IsNullOrWhiteSpace($OutputPath)) {
    $fileName = 'clipboard-image-search-' + [Guid]::NewGuid().ToString('N') + '.png'
    $OutputPath = Join-Path ([System.IO.Path]::GetTempPath()) $fileName
}

try {
    $image.Save($OutputPath, [System.Drawing.Imaging.ImageFormat]::Png)
    $file = Get-Item -LiteralPath $OutputPath
    [pscustomobject]@{
        path   = $file.FullName
        width  = $image.Width
        height = $image.Height
        bytes  = $file.Length
    } | ConvertTo-Json -Compress
}
finally {
    $image.Dispose()
}
