# Roadmind

Traffic lights that think about people.

**Try it live:** https://road-mind-techarenax.onrender.com/  
(It's on Render's free plan, so the first visit can take up to a minute to wake up. Details in [Why it's slower online](#why-its-slower-online-than-on-a-laptop).)

I'm Ehsanul Alam, a CSE student at International Islamic University Chittagong. This is my solo entry (team **0 Risk**) for the TechArenaX Vibe Coding Challenge Season 01. Roadmind started a few weeks earlier at the CoU AI Hackathon 2026, where my teammates and I built the first version as team IIUC_ZeroCode. Their names are at the bottom.

## Why I made this

Stand at any busy junction in Chattogram or Dhaka for five minutes and you'll see it. The signal is either on a fixed timer or not working at all, so a traffic sergeant runs it by hand. A bus with forty people sits at a red light while the green goes to a road with two cars on it. The timer has no idea.

Most "smart signal" ideas count vehicles. That still treats a bus and a car the same. I wanted the signal to count **people** instead.

Roadmind watches the camera that's already at the junction, works out how many people are waiting on each road, and tells the officer in Bangla which road should get more green. The officer decides:

- **Accept** sends the new timing to the lights straight away
- **Override** lets him set his own time and note a reason
- if he does nothing, the lights keep running on their normal timer, same as today

Roadmind never changes a light by itself.

## Counting people, not cars

The camera can't see inside a bus, and for privacy it shouldn't. So each vehicle counts as the average number of people it usually carries:

| Vehicle | People (average) |
|---|---|
| bus | 40 |
| leguna | 12 |
| battery rickshaw | 4 |
| CNG | 3 |
| rickshaw | 2 |
| car | 1.5 |
| motorbike | 1.3 |
| truck | 1.2 |
| bicycle | 1 |

"1.5 people per car" sounds odd for one car, but it's an average: ten cars is about fifteen people. The officer can change these numbers under **Assumptions**, since a bus in Dhaka isn't as full as one in a small town, or the other way round.

A quick example: one bus on Road 1 (about 40 people) and ten motorbikes on Road 2 (about 13). Count vehicles and Road 2 wins. Count people and Road 1 wins. Roadmind gives the green to Road 1.

## What's in the app

**Live advice.** Roadmind watches the video, finds the roads on its own (it watches which way traffic moves for about 20 seconds), and gives fresh advice every cycle in Bangla and English. You can only decide on each advice once, then the buttons lock until the next one. The speaker button reads the advice out loud in Bangla, and "Why? Show the numbers" opens the people, vehicles and green times behind it. Next to each road you can see the idea at a glance, for example "1 vehicle → ~80 people".

**Traffic lights.** A panel shows the lights with red, yellow and green and a countdown. They run the normal timer until the officer accepts or overrides. Yellow is always 3 seconds and Roadmind never touches it.

**Ask Roadmind.** A chat that opens from the top bar. The officer can type the way he'd text a colleague, in Bangla, Banglish or English:

- "রোড ২-এ মেলার ভিড় আসছে, দ্বিগুণ হবে, ১ ঘণ্টার প্ল্যান দাও"
- "office chutir por road 1 ar road 3 e bhir barbe, 45 minute"
- "Road 2 will get empty in half an hour"
- "এখন কোন রাস্তায় কত মানুষ?" or "বৃষ্টিতে কী করব?"

It works for any road, several roads at once, anything from 5 minutes to 4 hours, and crowds that grow or shrink. For a plan it replies in Bangla with the green time for each road before and after, how many people would still be stuck at the end with the normal timer versus the plan, and a warning when the crowd is too big for the lights alone and extra police are needed. The plan also lands on the advice card. If the officer accepts it, the lights run it for that long and then go back to normal.

The chat remembers. Each junction keeps its own conversation, so it's still there after a reload, and a follow-up like "ar 30 minute barao" builds on the last plan. People type fast and misspell things ("raod 2", "utsob", "bhiiir", "dubble", "30 mint"), so every word is matched to the closest word Roadmind knows before it works out the question. "New chat" clears it.

**Heavy rain.** This came from a challenge the judges gave us on the final day of the CoU hackathon. In heavy rain a bus or rickshaw can hide partly behind a truck, so the camera counts too few people on that road. For every truck, Roadmind checks whether another vehicle's box is at least 20% covered by it. It knows it's raining when the officer presses the rain button or when the picture turns blurry. If both happen, it doesn't cut any road's green time. It keeps the current split and says why. Taking time away from a road because of a bad count could make a whole bus wait longer, so it plays safe.

**Also:** an Emergency button that gives an ambulance's road green first (simulated for now), Upload video to try any traffic clip, and a log of every decision with a blurred snapshot.

## How a plan is worked out

1. Gemini (if there's a key) reads the officer's message and fills in a small form: which roads, how much the crowd will change, for how long. Without internet, my own word rules fill in the same form.
2. The camera gives how many people are waiting on each road right now.
3. A crowd builds up gradually, so over the whole period a road that "doubles" has about 1.5 times today's load on average.
4. The 120-second cycle is shared by people. Every road gets at least 10 seconds and at most 60. A road that's getting busier never loses green, and a road that's emptying never gains any.
5. Going minute by minute, it works out how many people arrive and how many get through, with the normal timer and with the plan. That's where the "people stuck" numbers come from.
6. Gemini writes the reply in natural Bangla. If its reply contains any number Roadmind didn't give it, the reply is thrown away and Roadmind's own Bangla text is used instead.

So the AI reads the question and writes the sentence, but every number comes from the camera and the rules above. I can show where each one came from.

## About the demo

The demo runs on a **recorded** 40-second traffic clip on a loop, not a live junction camera. The code for everything is there, but a few things can only be shown, not fully seen:

| Feature | In the demo | At a real junction |
|---|---|---|
| Traffic lights | a lights panel inside the app | Accept sends the timing to the real signal controller |
| Crowd plan | the plan, its numbers and the lights changing | the crowd actually grows and the plan runs its full length |
| Heavy rain | the rain button and the "no green is cut" message (the clip is from a dry day) | real rain blurs the picture and Roadmind notices on its own |
| Emergency | a simulated ambulance on the road you pick | an ambulance detected or reported on a real road |
| Waiting time | resets every 40 seconds when the clip loops | keeps growing as long as vehicles really wait |
| Advice | the same traffic repeats, so advice repeats too | traffic changes all day, and so does the advice |

The advice in the demo shows how Roadmind decides. It isn't a real decision for a real junction. The backend is the same one that would run there; only the video source and the link to the lights would change.

The Upload button is only there so judges and I can try other footage. At a real junction the CCTV camera is connected once during setup (its RTSP link goes in that junction's file in `junctions/`), and the officer just sees the advice, the chat and the lights.

## What happens inside

Every few frames:

1. Read a frame from the video or CCTV (`app/video/source.py`).
2. Find vehicles and people with YOLO11n and follow each one with ByteTrack, so we know how long it's been waiting (`app/video/detector.py`, `app/video/tracker.py`).
3. Count what's inside each road area and turn vehicles into people with the averages above (`app/core/people.py`). For every truck, also count how many vehicles are partly behind it.
4. Check whether the picture is dark, blurry or blocked (`app/video/confidence.py`).

Once per cycle, or when the officer asks, Roadmind decides (`app/core/advisor.py`, `app/pipeline.py`). It goes through these in order and stops at the first one that applies:

1. No roads found yet: no advice, keep looking.
2. Camera confidence is low and there's no emergency: don't guess, keep the normal timer.
3. Emergency: that road gets 30 seconds of green first, the rest share what's left.
4. No vehicles at all: keep the current timing.
5. Rain and a vehicle partly behind a truck: keep the current split, cut nobody.
6. Otherwise: share the cycle by people waiting, 10 to 60 seconds per road. A road where someone has waited more than 2 minutes goes first, and 8 or more people waiting to cross get extra walking time.
7. If no road would gain at least 3 seconds, say the current plan already fits.

The numbers then go into a Bangla and English sentence (`app/core/explain.py`), and the advice, numbers and a blurred snapshot are saved in SQLite (`app/db.py`). Override seconds are kept between 10 and 60, and the reason is saved too.

## Rules it always follows

- every road gets between 10 and 60 seconds of green
- anyone waiting more than 2 minutes goes first
- 8 or more people waiting to cross get extra walking time
- if the camera can't see well, it doesn't guess
- a bus detected with low confidence counts as a truck, so 40 people aren't added by mistake
- no number plates are read, no faces are identified, and the video stays on the computer

## Tools

| For | I used |
|---|---|
| Finding vehicles and people | YOLO11n (Ultralytics) |
| Following each vehicle and timing the wait | ByteTrack (built into Ultralytics), supervision |
| Reading video and drawing on it | OpenCV |
| Server | Python, FastAPI, Uvicorn |
| Live updates in the page | Server-Sent Events, MJPEG video stream |
| Decision log and chat memory | SQLite |
| Reading questions and writing Bangla replies | Google Gemini (optional) |
| Understanding Banglish and typos | my own word list + Python's `difflib` |
| Bangla voice | edge-tts, with the browser's voice as a fallback |
| Dashboard | plain HTML, CSS and JavaScript; Barlow Condensed, IBM Plex and Hind Siliguri fonts |
| Hosting | Docker, Render |
| Tests and code style | pytest, ruff |

**AI tools I used to build it:** Claude (by Anthropic) helped me write much of the code and these docs, working from my ideas and feedback. Gemini runs inside the app for the chat and the Bangla sentences, and YOLO11n is the detection model. All licences are listed in [CREDITS.md](CREDITS.md).

What it doesn't use: no number-plate reading, no face recognition, no paid AI service it depends on (Gemini is optional), no cloud storage of video, and no graphics card. It all runs on a normal CPU.

## Running it on your computer

You need Python 3.11 or newer. I used 3.14 on Windows.

The first time:

```
py -3.14 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
```

After that:

```
.venv\Scripts\activate
python -m uvicorn app.main:app
```

Open http://localhost:8000. The first run downloads the YOLO model, and after that it works without internet, apart from Gemini and the Bangla voice. To use Gemini, put your key in `.env` after `GEMINI_API_KEY=`, and keep that file off GitHub.

To try your own footage, press Upload video. It works best with a camera that's high up and sees traffic coming from at least two directions.

Things that tripped me up on Windows:

- `pip.exe` blocked by Application Control: use `python -m pip` instead
- an error about Visual C++ or `c10.dll`: install https://aka.ms/vs/17/release/vc_redist.x64.exe
- "running scripts is disabled": run `Set-ExecutionPolicy -Scope Process Bypass` first
- some buttons look empty after updating: press Ctrl + F5 in the browser

Tests: `python -m pytest`.

## Running it online

The live version is at https://road-mind-techarenax.onrender.com/.

There's a Dockerfile, so it runs on Render or any Docker host. The junction clip (`data/clips/demo.mp4`) is in the repo, so the online version starts on its own. On Render, set these environment variables:

| Key | Value |
|---|---|
| `ROADMIND_SLOW_MODE` | `1` |
| `ROADMIND_IMG_SIZE` | `320` |
| `GEMINI_API_KEY` | your key (optional) |

### Why it's slower online than on a laptop

Render's free plan gives a small slice of one CPU and no graphics card. On my laptop the AI looks at 10 to 20 pictures a second; online it manages about one. To keep things watchable, the video plays at normal speed and the AI works on the newest picture it can grab, so the boxes around vehicles lag a little and jump instead of sliding. The counts and advice stay correct, because traffic doesn't change much in a second. The stream is also sent smaller and at about 12 pictures a second so it loads on slow internet.

A few other things you might notice:

- the first visit can take up to a minute, because a free Render app goes to sleep when nobody's using it and has to wake up and load the model
- a newly uploaded video takes longer to start, since it has to upload first and Roadmind has to watch the cars move before it can find the roads (the included clip already has its roads saved)
- uploads work best under 25 MB
- chat replies through Gemini take a few seconds; without a key they're instant but in fixed sentences
- everyone who opens the link shares the same small server, so it slows down with more visitors

For full speed, run it locally.

## What's not done yet

- the model doesn't recognise CNGs, rickshaws or legunas yet. It needs training on Bangladeshi vehicles
- people per vehicle is an estimate, not a real count, and sometimes a lorry is detected as a bus
- the crowd change in a plan comes from the officer. Next, I want the camera to re-check every few minutes and adjust the plan itself
- road names come from the junction file. Later I'd like to use a map service so Roadmind knows which road is which
- it hasn't been tested at a real junction, so I can't say yet how much waiting time it saves. The lights panel stands in for a real signal controller
- accuracy hasn't been measured on a large dataset. `scripts/evaluate_counts.py` compares the AI's count with a hand count
- the demo uses a recorded stock clip, not a live camera
- Emergency is a simulation; it doesn't detect ambulances yet
- without a Gemini key, the chat uses my own rules and fixed sentences
- Gemini and the Bangla voice need internet; everything else works offline

## Licence and credits

YOLO is AGPL-3.0, so Roadmind is open source under the same licence. Every library, model and font is listed with its licence in [CREDITS.md](CREDITS.md).

## Team

**0 Risk**, TechArenaX Vibe Coding Challenge Season 01
- Ehsanul Alam (solo)

**IIUC_ZeroCode**, CoU AI Hackathon 2026, who built the first version of Roadmind together
- Ehsanul Alam
- K.A Shahriar Rubaiyat
- MD. Ikram Hossain Sami
