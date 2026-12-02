# Daily Job Finder

`google-search.html` builds Google search links. Open it directly in a browser.

`find_jobs.py` reads JobTech / Platsbanken and writes a list of individual
posting links to `latest.md`. It uses no LLM API. Edit `settings.json` for
the region, role aliases and rolling publication window. An empty regions
list searches all JobTech locations. Stockholms län can be used as a single
region to cover the entire county. With Python 3.11+:

```powershell
python .\find_jobs.py
python .\find_jobs.py --applied .\applied.txt
```

The optional local history file contains one previously applied URL per line.
The report applies a title-based keyword filter and screens explicit language
and licence requirements. It reports source failures separately. Publication
times are from Platsbanken. Company-site monitoring and delivery scheduling
require separate setup.
