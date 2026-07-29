# Telecom Chatbot Benchmark App

This application implements the benchmark from `requirements.md` and the strategy in `BMAD_ANALYSIS.md`.

## What it benchmarks
It compares three optimization strategies using **two different OpenAI models**:
1. `baseline_large_long`: Model 1 + long prompt (~2000 tokens), no cache
2. `tiered_routing`: Route simple intents to Model 2, complex to Model 1
3. `large_short_cache`: Model 1 + short prompt (~400 tokens) + cache

For each option, it measures:
- latency (real API latency when using OpenAI)
- prompt tokens (accurate token count using tiktoken)
- completion tokens (accurate token count using tiktoken)
- approximate cost (based on actual token usage from .env pricing)
- quality pass/fail (rubric)
- cache hit rate (where applicable)

## Setup

### 1. Install dependencies

```powershell
pip install -r requirements.txt
```

### 2. Configure models and API key in `.env` file

Copy the example file:
```powershell
Copy-Item .env.example .env
```

Edit `.env` with your OpenAI API key and model choices:

```env
# OpenAI API Configuration
OPENAI_API_KEY=sk-your-api-key-here

# Model 1: Model for baseline strategy (usually the more capable/expensive model)
MODEL_1_NAME=gpt-4-turbo
MODEL_1_INPUT_COST_PER_1K=0.01
MODEL_1_OUTPUT_COST_PER_1K=0.03

# Model 2: Model for optimization/tiered routing (usually a smaller/cheaper model)
MODEL_2_NAME=gpt-3.5-turbo
MODEL_2_INPUT_COST_PER_1K=0.0005
MODEL_2_OUTPUT_COST_PER_1K=0.0015

# Benchmark configuration
BENCHMARK_REPEATS=5
BENCHMARK_SEED=42
OUTPUT_CSV=benchmark_results/results.csv
LANGUAGE=en
```

**Available Model Combinations:**

| Model 1 (Baseline) | Model 2 (Optimized) | Use Case |
|---|---|---|
| gpt-4-turbo | gpt-3.5-turbo | Compare high-quality vs cost-effective |
| gpt-4-turbo | gpt-4o-mini | Compare full GPT-4 vs lighter variant |
| gpt-4 | gpt-3.5-turbo | Compare older GPT-4 vs newer turbo |

## Run

### Mode 1: Real OpenAI API (Recommended for accurate results)

After setting up `.env` with your API key:

```powershell
python telecom_benchmark.py
```

**What this gives you:**
- ✅ Real OpenAI API calls using models from .env
- ✅ Accurate token counting via tiktoken
- ✅ Real latency measurements from API
- ✅ Actual cost based on token usage and pricing from .env
- ⚠️  **Note:** This will cost real money (~$0.10-0.50 for a full benchmark run depending on models)

**Output shows:**
```
🔴 MODE: REAL OpenAI API
   Model 1 (Baseline): gpt-4-turbo
     Input: $0.0100/1K | Output: $0.0300/1K
   Model 2 (Optimized): gpt-3.5-turbo
     Input: $0.0005/1K | Output: $0.0015/1K
   Using accurate token counting via tiktoken
```

### Mode 2: Simulation (No API key or no .env)

If OPENAI_API_KEY is not set in .env, the benchmark automatically runs in simulation mode:

```powershell
python telecom_benchmark.py
```

**What this gives you:**
- 📊 Deterministic simulation
- ✅ Fast (no API calls)
- ✅ Free (no costs)
- ❌ Token counts are approximations (word-based)
- ❌ Latency is simulated

## Command-line Arguments

You can override .env settings with command-line arguments:

```powershell
# Custom repeats and language
python telecom_benchmark.py --repeats 10 --lang fr

# Custom output file
python telecom_benchmark.py --output my_results.csv

# Custom seed for reproducibility
python telecom_benchmark.py --seed 123
```

## Output

### Console Output
- Comparison table by question and strategy
- Summary with p50/p95 latency, average tokens, average cost, pass rate, cache hit rate
- Shows whether running in "REAL OpenAI API" mode or "Simulation" mode
- Displays the models and pricing from .env file

### CSV File
- Detailed run log at path specified in .env `OUTPUT_CSV`
- Contains actual results from OpenAI or simulated results
- Used by the Streamlit dashboard for visualization

## Interactive Dashboard (Streamlit)

Visualize benchmark results with an interactive Streamlit UI:

```powershell
streamlit run streamlit_dashboard.py
```

The dashboard includes:
- **Overview**: Key metrics (cost savings %, latency improvement %, quality pass rate)
- **Strategy Comparison**: Charts comparing latency, cost, and pass rates across strategies
- **Per-Question Analysis**: Heatmaps showing performance by question and strategy
- **Cache Analysis**: Cache hit rates and latency impact
- **Insights & Recommendations**: Decision thresholds and go/no-go recommendation
- **Bilingual Support**: Toggle between English and Français

The dashboard automatically loads results from the CSV file (path from .env).

## Comparing Different Models

### Comparing gpt-4-turbo vs gpt-3.5-turbo (recommended)

```env
MODEL_1_NAME=gpt-4-turbo
MODEL_1_INPUT_COST_PER_1K=0.01
MODEL_1_OUTPUT_COST_PER_1K=0.03

MODEL_2_NAME=gpt-3.5-turbo
MODEL_2_INPUT_COST_PER_1K=0.0005
MODEL_2_OUTPUT_COST_PER_1K=0.0015
```

### Comparing gpt-4-turbo vs gpt-4o

```env
MODEL_1_NAME=gpt-4-turbo
MODEL_1_INPUT_COST_PER_1K=0.01
MODEL_1_OUTPUT_COST_PER_1K=0.03

MODEL_2_NAME=gpt-4o
MODEL_2_INPUT_COST_PER_1K=0.015
MODEL_2_OUTPUT_COST_PER_1K=0.06
```

## Security Notes

- **Never commit `.env` file to git** - it contains your API key
- Add `.env` to `.gitignore`
- Use `.env.example` to document configuration without secrets
- Rotate your API key if you accidentally commit it

## Cost Estimates

**Real API Mode (varies by model):**
- gpt-4-turbo: ~$0.20-0.50 per full benchmark run
- gpt-3.5-turbo: ~$0.01-0.05 per full benchmark run
- gpt-4o: ~$0.30-0.60 per full benchmark run

**Simulation Mode:**
- Free, uses word-based token approximation

## Troubleshooting

### "Could not initialize OpenAI client"
- Check that `OPENAI_API_KEY` is set correctly in `.env`
- Verify your API key is valid
- Ensure you have internet connectivity

### Models not found / token counting errors
- Verify model names in `.env` are correct (e.g., `gpt-4-turbo`, not `gpt4-turbo`)
- Check that tiktoken supports your chosen models
- Try using `gpt-3.5-turbo` or `gpt-4-turbo` as fallback

### CSV file permissions error
- Ensure `benchmark_results/` directory exists and is writable
- Check that the path in `OUTPUT_CSV` is valid
