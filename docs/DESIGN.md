# Interface design

The page has one idea: **a trainee should always see what was measured, what a model wrote, and what is uncertain.** It is a study tool, not an imitation cockpit.

| Before | After |
| --- | --- |
| ![The earlier page](images/redesign-before.png) | ![The redesigned page](images/redesign-after.png) |

*Unedited screenshots of the same replay moment at 1440 × 900, from the first redesign.*

| Night Flight | Day Flight |
| --- | --- |
| ![The page with a drawn night sky](images/illustrated-night.png) | ![The page with a drawn day sky](images/illustrated-day.png) |

*The page today, with the same layout and newer colours, background and icons.*

## Decisions

| Decision | Principle |
| --- | --- |
| Two plain areas: 40% replay, 60% conversation. Space separates the parts, not cards | Gestalt proximity, visual hierarchy |
| A calm sky behind the page and one accent colour. Amber and red appear only for cautions and errors, always with words | Attention goes to what matters; no information by colour alone |
| Three text sizes for content, two weights. Inter if it is installed, otherwise the system font | Consistency, works offline |
| Only the six current readings are always visible. Trends, earlier readings and data sources open on request | Progressive disclosure, less cognitive load |
| A missing or old reading says so next to its value, without opening anything | Human factors: a problem must not be hidden |
| Trend lines have a smallest range, so that a 10 ft wobble does not look like a climb. Old readings are dashed and missing ones leave a gap | A display must not suggest more than the data shows |
| The question box stays in place and names the moment it asks about. Enter sends | Familiar chat pattern, visible status |
| One main button in each area. Other actions are plain text, with targets that grow on touch screens | Hick's Law, Fitts's Law |
| Comparison is a mode, off by default. It shows both answers side by side | Focus on one task at a time |
| Cautions found by code stay visible below an answer. Passages, readings and technical details open on request, or from a citation | Uncertainty first, evidence on demand |
| Small drawings show attitude, heading and trends. They jump to a new reading without a transition | A picture must not show values that were not recorded |
| The sky is invented, and the page never presents it as flight data. No stars stand behind the readings at usual window sizes, because a dot could look like a decimal point | Decoration must not be mistaken for data |
| Without a model, the replay and the recorded comparisons still work, and the page says so | Nielsen: visible status, error recovery |

## Comparisons

**Vanilla Qwen and AeroTutor** use the same Qwen3-4B base weights. The vanilla side is `POST /chat` with the question only. The AeroTutor side is `POST /ask` with E3, which adds readings, calculated changes and handbook passages. Two limits:

- The vanilla side still has AeroTutor's short tutor instructions, which ask it to say when information is missing. The instructions of the two sides are similar, but not identical.
- The comparison shows what context adds. It is not an evaluation, and an AeroTutor answer can still be wrong.

**E3 and E8** can be added to any question, beside each other, with the same evidence.

**Live and recorded.** Answers from the running model are marked *Live*. Three comparisons are stored in [`recorded.json`](../frontend/src/recorded.json), appear in comparison mode and are marked *Recorded* with their date. None of the three needs the handbook, so they show no citations. Their questions were chosen first, each was asked once, and the answers are unedited. The order on the page was chosen afterwards. They include a failure: in the third, AeroTutor first says that two contradicting readings agree, and the note by code shows that they do not. To record them again with both programs running:

```powershell
python -m scripts.record_examples
npm --prefix frontend run build
```

## Accessibility and screen sizes

Every control works with the keyboard, focus is visible, and a link skips to the question. Targets grow on touch screens.

**Settings, Display & Accessibility** offers night, day or system theme, colourblind-friendly colours, high contrast with solid backgrounds, three text sizes, and the background if the [optional photograph](ARCHITECTURE.md#frontend) exists. The choices are kept in the browser.

| Motion | What moves |
| --- | --- |
| Standard | The sky, the aircraft in the logo and the empty chat, the status light and the Play button, slowly. Panels slide, new messages rise |
| Reduced | Nothing drifts, floats or pulses. Short fades stay |
| Off | Nothing. The replay and its instruments still update |

If the system asks for reduced motion, Standard becomes Reduced, and the settings say so. In Windows this is *Settings, Accessibility, Visual effects, Animation effects*.

The first redesign was checked as follows. At widths of 320, 390, 768, 1024, 1280, 1440 and 1920 pixels, the page had no sideways scrolling and the automatic axe-core check found no violations, with comparison off, on and with every section open. Such a check finds only some problems, and no test with a screen reader or with trainees was done.

No package or web font was added.
