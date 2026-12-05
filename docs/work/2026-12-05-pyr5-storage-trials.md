# PYR5 explicit storage design trials

The existing CMD design investigation in #379 pinned the predicate
that recognizes the trial control and the callback that returns
without acquiring outlet geometry. Use the existing fixed-storage
project workflow for explicit engineering candidates. Each candidate
supplies its chosen catchment storage definition, outlet geometry,
initial condition and storm through the supported CATG/PAR/STM or
typed project contracts.

Create one identified project per candidate and keep its original
source inputs. Run the existing batch command once per project in
the declared trial order. Each project can itself contain multiple
supplied events under the supported event contract. Distinct output
prefixes retain one JSON, CSV and text set per trial. A PowerShell
example uses two explicit projects.

```powershell
$trials = @(
    @{ Project = 'projects/weir-base.json'; Output = 'results/weir-base' }
    @{ Project = 'projects/weir-drawdown.json'; Output = 'results/weir-drawdown' }
)
foreach ($trial in $trials) {
    python -m pyrorb.project_batch $trial.Project $trial.Output --engine python-cmd
    Write-Output ("{0} exit {1}" -f $trial.Project, $LASTEXITCODE)
}
```

For each computed outcome the JSON carries the complete hydrographs,
named storage taps and time grid. The fixed-storage diagnostics include
the storage and outlet parameters, peak discharge, peak storage and
a calculated peak elevation when the supplied relation defines one.
The per-trial status and diagnostics identify failures during
calculation. Source validation errors occur at project creation or
loading and are also reported by the command. Continue processing the
remaining independently named trials.

The local command-line check ran a free-weir candidate, an unsupported
datum-above-crest candidate, and an elevation-drawdown candidate in
order. Their exit codes were 0, 2 and 0. Each produced its own
JSON, CSV and text. The failure retained the structured
`cmd_weir_rating` diagnostic and the later trial ran independently.

This provides the explicit engineering inputs and results of the
fixed-storage trial task through the existing workflow. Automatic
interactive trial entry and selection in RORBwin remain separate.

