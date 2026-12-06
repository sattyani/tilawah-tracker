# Tilawah Tracker

Tracking a person's daily Quran reading through the Madinah Mushaf, from page 1 to page 604, one Khatma after another.

## Language

### The Mushaf

**Mushaf**:
The 604-page Madinah Mushaf, the fixed copy of the Quran all reading is measured against.
_Avoid_: Quran (when meaning the physical pages), book

**Page**:
One of the 604 numbered pages of the **Mushaf**.

**Juz**:
One of the 30 fixed divisions of the **Mushaf**.
_Avoid_: Part, chapter

### Reading

**Reader**:
A person who reads the **Mushaf** and tracks their **Khatmas**. Each **Reader** has exactly one **Account**.
_Avoid_: User

**Account**:
The means by which a **Reader** signs in to Tilawah Tracker; it belongs to exactly one **Reader**.
_Avoid_: User, profile, login

**Khatma**:
One complete reading of the **Mushaf**, from **Page** 1 to **Page** 604. A **Reader** has exactly one current **Khatma** at a time; earlier ones are completed **Khatmas**, numbered 1, 2, 3… in the order they started.
_Avoid_: Cycle, round

**Khatma start**:
The day a **Khatma** begins. The first **Khatma** starts on the **Reader**'s first **Position** update; each later one starts the day after the previous **Khatma** was completed, or that same day if the **Reader** updates their **Position** again on it.
_Avoid_: Cycle start

**Complete a Khatma**:
The **Reader**'s explicit act of marking their current **Khatma** as finished once their **Position** is 604; reaching **Page** 604 alone does not complete it.
_Avoid_: Finish, close, end

**Duration**:
The number of days from the start of a **Khatma** to its completion.
_Avoid_: Length, days taken

**Position**:
The last **Page** a **Reader** has fully read in their current **Khatma**; 0 when nothing has been read yet. Reading resumes on the following **Page**.
_Avoid_: Last stop, current page, bookmark

### Pace and goals

**Pace**:
The average number of **Pages** a **Reader** reads per day.
_Avoid_: Speed, rate

**Goal**:
The number of days a **Reader** aims to take to complete one **Khatma**.
_Avoid_: Target, KPI

**Daily Target**:
The number of **Pages** per day needed to meet the **Goal**.
_Avoid_: Target (alone), quota

**On Track**:
A **Reader** whose **Pace** meets or exceeds their **Daily Target**; otherwise they are **Behind**.
_Avoid_: KPI ok, meeting target
