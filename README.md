# PhysioMind

Backend engine, built in phases against the architecture plan. All three domains (CardioMind, PulmoMind, NeuroMind) now exist;
next are cross-domain hardening (Phase 4), the LLM interpreter and report (Phase 5), the frontend, and Docker.

```
cd backend
pip install -e ".[dev]"
pytest                      # 141 tests
```

## Frontend (in progress)

```bash
cd frontend
pnpm install
pnpm dev                    # fixture mode by default in development
pnpm test                   # schema invariants, formatting, stage reducer, copy lint
pnpm typecheck && pnpm build
```

- The Next.js app builds against **generated fixtures**, not invented data. Regenerate them from the backend with
  `cd backend && python scripts/export_fixtures.py`; MSW serves them in development.
- Set `API_INTERNAL_URL` (including `/api/v1`) to proxy a real service; set `NEXT_PUBLIC_MOCK=1` to force fixtures.
  See `frontend/.env.example`.
- The frontend only formats, sorts and filters API values. It never smooths, interpolates, ranks or fills a gap.
- Not connected yet because the backend has no HTTP layer: upload/analysis endpoints, SSE stage events, signal plots,
  the AI report and PDF export. Each is a typed TODO with a designed "not available" state, never fabricated output.

## Phase 0 (done): evidence schema, ranking, probing
- `core/schema.py`     parameter / finding / result models with enforced evidence invariants
- `core/ranking.py`    priority queue: neutral unknowns, reliability gate, mechanical rank explanations
- `probe/`             content-based identification (EDF/EDF+/BDF, delimited text, XML/WFDB identification),
                       validation states, per-capability sufficiency

## Phase 1 (done): shared core + CardioMind
- `core/provenance.py` evidence ledger (every value carries an `ev_xxxx` provenance entry)
- `core/uncertainty.py` block bootstrap, circular intervals
- `core/quality.py`    NaN fill, flat-line fraction, mains-interference detection
- `cardio/detect.py`   Pan-Tompkins-style R detection, multi-lead consensus, beat templates, mains notch
- `cardio/delineate.py` QRS (slope), P-onset / T-end (15%-of-peak) on the median beat
- `cardio/analyze.py`  HR/RR/HRV, QRS/PR/QT/QTc, frontal axis (Einthoven/Goldberger), coupled R-wave amplitude,
                       unidentifiable source parameters, non-informative-signal gate
- `cardio/findings.py` timing irregularity, morphological variation, orientation shift; criteria scored per the plan
- `engine.py`          `analyze_file(path, "cardio")` -> validated, ranked `Result`

### Validation status (be precise about this)
- Known-truth **synthetic** ECG: HR/RR within interval; P-onset and T-end within interval of the analytic truth;
  axis within interval for I/aVF, I/II, II/III at four angles. Empirical HR-interval coverage over 60 seeded
  realisations: 100% (intervals are conservative; mean relative width ~2%).
- Not yet validated against **real annotated recordings**. QRS/PR/QT values depend on the stated boundary definitions
  and are not interchangeable with clinician or other-algorithm measurements.
- Provisional gates (`MIN_CORR`, `MIN_CREST`, sufficiency thresholds) are not yet calibrated on real data.

## Phase 2 (done): PulmoMind
- `pulmo/units.py`      flow / volume / pressure unit normalisation (unknown units are never guessed)
- `pulmo/signals.py`    channel roles, flow<->volume derivation, pre-onset zero-flow offset, expiratory-polarity inference, breathing-signal gate
- `pulmo/forced.py`     FVC, FEV1 (ATS back-extrapolation), PEF, PIF, FEF25-75, FEF50, FET, BEV, concavity; multi-manoeuvre
- `pulmo/tidal.py`      cycle segmentation, rate, tidal volume, I/E durations, variability, volume-balance gate
- `pulmo/mechanics.py`  single-compartment resistance / compliance (OLS) with separability (coupling) and EIV allowances
- `pulmo/analyze.py`, `pulmo/findings.py`  parameters, unknowns, findings; `core/params.py` shared parameter factory

### PulmoMind validation status
- Known-truth **synthetic** spirometry and tidal breathing: all declared parameters within interval across 5 curve/noise/rate settings.
- Empirical interval coverage (synthetic, seeded): FVC 92%, FEV1 100% (160 realisations); resistance/compliance 98% (measured
  volume) and 100% (integrated volume) over 50 realisations. FVC is slightly below the nominal 95%.
- Spirometry intervals are definition-sensitivity ranges plus stated error allowances, NOT statistical confidence intervals.
- Not yet validated on real spirometry or ventilator recordings. Forced-manoeuvre and breathing gates are provisional.
- Resistance/compliance assume passive ventilation (not verifiable from a file); that is stated on every such parameter.

## Phase 3 (done): NeuroMind
- `neuro/prep.py`          units to uV, flat / variance-outlier channels, mains notch, windowing, artefact-window rejection
- `neuro/spectra.py`       windowed spectra, aperiodic (1/f) fit with one-sided clipping, bootstrap-stable peak detection, band power
- `neuro/bursts.py`        band envelope bursts relative to the recording's own median envelope
- `neuro/connectivity.py`  bias-corrected coherence + imaginary coherence from windowed cross-spectra (bootstrap over windows)
- `neuro/analyze.py`, `neuro/findings.py`  parameters, unknowns, findings (persistent oscillation, bursts, spectral change,
                           synchrony change, spatial focus); source locations / orientations / conductivity always Unknown

### NeuroMind validation status
- Known-truth **synthetic** EEG: dominant frequency, absolute / relative band power, RMS amplitude, aperiodic exponent, burst
  onsets and coherence within declared intervals; posterior/anterior alpha ratio within interval.
- Empirical interval coverage (synthetic, seeded, 225 checks): absolute band power 93%, relative band power 94%, dominant
  frequency 100%, coherence 100% (30 realisations). Window-bootstrap intervals are inflated by an empirical x1.3 factor
  (raw bootstrap covered 89%); that factor is provisional.
- A noise-only (flat, no-peak) spectrum yields no neural claims; an aperiodic-only (1/f) spectrum is reported with an explicit
  warning that it cannot be told apart from non-neural 1/f noise.
- Not yet validated on real EEG. Peak ratio, burst factor, artefact limits and the EEG-likeness gate are provisional.
- Coherence is NOT neural connectivity (volume conduction, shared reference); the imaginary part is reported beside it.
- Runtime: a 19-channel, 10-minute recording takes ~40 s and ~625 MB (needs streaming / faster bootstrap in Phase 4).

## Known gaps
ECG-XML and WFDB `.dat` readers, FastAPI layer, streaming reads for very large files, EDF+ gap timing,
LLM interpretation, frontend, Docker.
