# Third-party components

FundFit's own code is under the MIT licence (`LICENSE`). It uses the components below, each
under its own licence. Versions are those pinned in `requirements.txt` and their dependencies,
as installed on 2026-12-14. Licence names are taken from each package's metadata.

## Runtime libraries (direct)

| Package | Version | Licence | Role |
| --- | --- | --- | --- |
| streamlit | 1.68.0 | Apache-2.0 | web interface |
| langgraph, langgraph-checkpoint | 1.3.2, 4.3.2 | MIT | pipeline graph, human checkpoints |
| pydantic | 2.14.4 | MIT | validation of every model reply |
| httpx | 0.29.0 | BSD-3-Clause | calls to model providers and web pages |
| pypdf | 7.3.1 | BSD-3-Clause | text of PDF calls |
| trafilatura | 2.4.0 | Apache-2.0 | text of web pages |
| PyYAML | 6.0.4 | MIT | sample files |
| fastapi | 0.168.1 | MIT | API of the web interface (`requirements-web.txt`) |
| uvicorn | 0.56.0 | BSD-3-Clause | server of the web interface (`requirements-web.txt`) |

## Runtime libraries (pulled in by the ones above)

| Package | Version | Licence |
| --- | --- | --- |
| altair | 6.4.0 | BSD-3-Clause |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| courlan | 1.5.0 | Apache-2.0 |
| dateparser | 1.5.1 | BSD-3-Clause |
| distro | 1.9.0 | Apache Software License |
| h11 | 0.16.0 | MIT License |
| htmldate | 1.11.0 | Apache-2.0 |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpcore2 | 2.18.1 | BSD-3-Clause |
| httpx2 | 2.18.1 | BSD-3-Clause |
| idna | 3.22 | BSD-3-Clause |
| itsdangerous | 2.2.0 | BSD License |
| Jinja2 | 3.1.6 | BSD License |
| jsonpatch | 1.48 | BSD-3-Clause |
| jsonpointer | 3.12 | BSD-3-Clause |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| langchain-core | 1.9.4 | MIT License |
| langchain-protocol | 0.0.22 | MIT License |
| langgraph-prebuilt | 1.1.3 | MIT |
| langgraph-sdk | 0.4.16 | MIT |
| langsmith | 0.16.12 | MIT |
| lxml | 6.2.1 | BSD-3-Clause |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| meteorjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) |
| narwhals | 2.31.0 | MIT |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| opentelemetry-api | 1.46.1 | Apache-2.0 |
| ormsgpack | 1.13.1 | Apache-2.0 OR MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.1.2 | BSD-3-Clause |
| pillow | 13.0.0 | MIT-CMU |
| protobuf | 7.37.0 | BSD-3-Clause |
| pyarrow | 26.0.1 | Apache-2.0 |
| pydantic_core | 2.50.5 | MIT |
| pydeck | 0.9.4 | Apache License 2.0 |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| pytz | 2026.6 | MIT License |
| referencing | 0.37.0 | MIT |
| regex | 2026.12.10 | Apache-2.0 AND CNRI-Python |
| requests | 2.34.2 | Apache Software License |
| requests-toolbelt | 1.0.0 | Apache Software License |
| rpds-py | 2026.9.1 | MIT |
| sniffio | 1.3.1 | MIT License; Apache Software License |
| starlette | 1.10.0 | BSD-3-Clause |
| tenacity | 9.2.1 | Apache-2.0 |
| truststore | 0.10.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| tzdata | 2026.6 | Apache-2.0 |
| tzlocal | 5.4.5 | MIT |
| urllib3 | 2.8.0 | MIT |
| uuid_utils | 0.20.0 | BSD-3-Clause |
| uvicorn | 0.56.0 | BSD-3-Clause |
| watchdog | 7.1.1 | Apache-2.0 |
| websockets | 17.4 | BSD-3-Clause |
| xxhash | 4.1.0 | BSD-2-Clause |
| zstandard | 0.26.0 | BSD-3-Clause |

## Web interface libraries (npm, versions pinned in `web/package-lock.json`)

The second interface (`web/`) ships 28 npm packages in its browser bundle (direct ones below, the
rest are their dependencies). Licences of the 28: 26 MIT, 1 Apache-2.0, 1 ISC. Nothing is loaded
from a third-party server at run time: the code and the styles are in the bundle and the fonts
are the system fonts.

| Package | Version | Licence | Role |
| --- | --- | --- | --- |
| react, react-dom | 19.3.1 | MIT | user interface |
| @radix-ui/react-collapsible, react-radio-group, react-slot | 1.2.4, 1.5.4, 1.5.3 | MIT | accessible disclosure, radio group and button-as-link parts |
| lucide-react | 1.92.0 | ISC | icons |
| class-variance-authority | 0.7.1 | Apache-2.0 | button variants |
| clsx, tailwind-merge | 2.1.1, 3.7.3 | MIT | class names |

Build and test tools (not shipped): vite 8.4.3 (MIT), tailwindcss and @tailwindcss/vite 4.3.5
(MIT), @vitejs/plugin-react 6.3.1 (MIT), typescript 5.9.3 (Apache-2.0), vitest 5.1.2 (MIT),
@playwright/test 1.66.0 (Apache-2.0), openapi-typescript 7.13.0 (MIT), @types/react and
@types/react-dom (MIT). Among their dependencies, 12 packages are under MPL-2.0 (a file-level
licence, used only while building, never shipped) and none is under a GPL licence.

## Development tools (not shipped in the app)

| Package | Version | Licence |
| --- | --- | --- |
| pytest | 9.2.0 | MIT |
| ruff | 0.17.7 | MIT |

## Models (called through free tiers, never shipped)

| Model | Provider | Use |
| --- | --- | --- |
| `openai/gpt-oss-120b` (open-weight) | Groq free tier | extraction, matching, drafting |
| `nvidia/nemotron-3.5-super-vl:free` | OpenRouter free tier | second, independent extraction |
| `gemini-2.5-flash` | Google AI Studio free tier | optional fallback; refused by the free tier in our tests |

The licence of each model is set by its publisher; see the provider's model page.

## Data

- Founder profiles in `samples/founders/` and the demo calls are fictional, written for this
  project, and under the MIT licence of the repository.
- The evaluation used five public web pages (addresses in `samples/calls/sources.yaml`). Their
  texts are not redistributed: `scripts/fetch_calls.py` downloads them again. Result files keep
  only short quotes, each with the address of its page.
