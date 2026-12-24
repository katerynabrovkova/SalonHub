# Onboarding a salon

Steps for the platform operator. Why it works this way: `docs/DECISIONS.md` § "Salon
onboarding".

## The salon's folder

Every salon has its own folder outside the repository, because its files hold personal
data. The workbook is always called `salon.xlsx`. The photos lie directly next to it, not in
a subfolder:

```
D:\salons\
  magnolia\
    salon.xlsx
    cover.jpg
    logo.png
    anna.jpg
    red-gel.jpg
```

## Create the workbook

The stack must be running (`docker compose up`). In PowerShell, from the repository root,
change the first three lines and run the whole block. It creates the folder when needed and
never overwrites an existing workbook.

```powershell
$folder = "D:\salons\magnolia"
$languages = "ka", "ru", "en"
$main = "ka"

$target = Join-Path $folder "salon.xlsx"
$temporary = "/tmp/salon-$([guid]::NewGuid()).xlsx"
if (Test-Path -LiteralPath $target) {
    "Already exists: $target"
} else {
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    docker compose exec backend python manage.py create_salon_template `
        --languages $languages --main-language $main --output $temporary
    if ($LASTEXITCODE -eq 0) {
        docker compose cp "backend:$temporary" $target
        docker compose exec backend rm $temporary
    }
}
```

The languages are `en`, `uk`, `ka` and `ru`; the main language must be one of those listed.

## Fill it in

The `Instructions` sheet of the workbook explains how to fill it in. For the photos:

- Enter the full file name with its ending, exactly as the file has it, letter case
  included. Windows hides the endings: in File Explorer, turn on View > Show > File name
  extensions.
- JPEG, PNG or WebP, at most 15 MB and 40 megapixels each; at most 300 photos and 1 GB
  together.
- The longest side should be at least 1200 pixels for the cover, 800 for works and their
  "before" photos, 400 for specialists and 256 for the logo.
