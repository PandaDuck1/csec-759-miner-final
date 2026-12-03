# Running MINER in Docker

## What's in this folder
```
miner-docker/
├── Dockerfile        # builds an image with .NET 5.0 + Python 3.8 + MINER at /home/MINER
├── MINER/            # the project itself (must stay named exactly "MINER")
└── SETUP.md          # this file
```

## 1. Build the image
```bash
cd miner-docker
docker build -t miner .
```
This will take a few minutes — it installs the .NET 5.0 runtime (via Microsoft's
install script, since 5.0 is out of support and no longer on the normal package
feeds) and the pinned Python packages from `requirements.txt` (torch 1.8.1,
scikit-learn 0.24.1, etc., which is why the image uses Python 3.8 on Ubuntu 20.04).

## 2. Run a shell in the container
```bash
docker run -it --rm -v $(pwd)/workdir:/home/MINER/workdir miner
```
`workdir` on your host gets mounted in so grammars/results survive after the
container exits.

## 3. Sanity-check the binaries
Inside the container:
```bash
./restler_bin_atten/restler/Restler --help
./restler_bin_atten/compiler/Restler.CompilerExe --help
```
If these print usage text, the .NET runtime install worked.

## 4. Compile a grammar from your target's OpenAPI/Swagger spec
This step is identical to upstream RESTler:
```bash
mkdir -p workdir/compile && cd workdir/compile
cat > config.json <<'EOF'
{
    "SwaggerSpecFilePath": ["/home/MINER/workdir/openapi.json"],
    "CustomDictionaryFilePath": null,
    "IncludeOptionalParameters": true,
    "UseQueryExamples": true,
    "UseBodyExamples": true
}
EOF
/home/MINER/restler_bin_atten/compiler/Restler.CompilerExe config.json
```
This produces `Compile/grammar.py` and `Compile/dict.json`.

## 5. Fuzz
```bash
/home/MINER/restler_bin_atten/restler/Restler fuzz \
    --grammar_file  workdir/compile/Compile/grammar.py \
    --dictionary_file workdir/compile/Compile/dict.json \
    --settings /home/MINER/restler_bin_atten/engine/engine_settings.json \
    --no_ssl \
    --time_budget 12
```
(Adjust paths/flags per the RESTler docs — MINER's engine consumes the same
grammar/dictionary/settings format: https://github.com/microsoft/restler-fuzzer)

## Things to know
- **Hardcoded paths**: the Python side (`attentionmodel_group/`, and
  `restler_bin_atten/engine/engine/core/datacollect.py`) hardcodes
  `/home/MINER/...` paths. That's why the Dockerfile copies the project to
  exactly `/home/MINER` inside the container — don't rename that directory.
- **.NET 5 is EOL**: the install script pulls straight from Microsoft's CDN,
  which still hosts old releases, but there's no guarantee that lasts forever.
  If the `dotnet-install.sh` step in the Dockerfile ever stops working, you'd
  need to either find an archived `dotnet-sdk-5.0` tarball or (more work)
  get MINER's/RESTler's actual C#/F# source and rebuild against a supported
  .NET version — this repo only ships compiled binaries, no source for the
  engine/compiler.
- **No GPU needed**: `torch==1.8.1` here is CPU-only in this setup; the
  attention model (`attentionmodel_group/attention.py`) trains on collected
  fuzzing data, not a huge model, so CPU should be fine for prototyping.
