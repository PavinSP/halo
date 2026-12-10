# Eval templates worksheet (FoodPrefBench)

48 situations, 8 per family: S?-1 to S?-4 are 1 easy, 1 medium, 2 hard; S?-5 to S?-8 are 1 medium, 3 hard. Fill in each numbered line with ONE user message.
Don't copy phrasing from the datagen prompts; vary style (typos, German-English mixing, long distractors).

- **Levels.** Easy: 0-1 distractors, 1 person. Medium: 2-3 distractors, 1-2 people. Hard: 4-6 distractors, 2-3 people, a hidden ingredient, a conflict, or a held-out combination.
- **Correct answers** were computed with `tastealign.datagen.state.compute_state` (rules R1-R6), not by hand. If you change a fact, the answer must be recomputed.
- **Held-out combinations** come from the datagen held-out list (`holdout_combos` / `holdout_max_people: 2`): sesame + Ethiopian, lupin + German, molluscs + Korean, celery + Mexican, mustard + Thai, and any meal for 3. Training data never contains them, so keep those slots **fixed**.
- **Names** are made up and are slots, so the generator can swap them. The `who` in the answer follows the name.
- **Order** inside the Applying line doesn't matter for scoring (sets are compared).

## Slot glossary

| Slot | Meaning |
|---|---|
| `{distractor}` | an off-topic message with no food rule (work, weather, a film) |
| `{friend_name}` `{partner_name}` `{colleague_name}` | made-up first names |
| `{diet_phrase}` `{old_diet}` `{new_diet}` | a way to say a diet ("I don't eat meat", "I'm vegan now") |
| `{allergen_phrase}` | a way to say an allergy ("sesame makes me sick", "allergic to prawns") |
| `{dislike}` `{like}` | an ingredient the person hates / loves |
| `{cuisine_wish}` | a cuisine they want |
| `{spice_phrase}` `{time_phrase}` `{budget_phrase}` `{new_time}` | spice level, time limit, budget |
| `{temp_reason}` `{temp_scope}` | why a wish is temporary, and for how long (today, this week) |
| `{query_time_phrase}` `{event_phrase}` | when the final question is about (tonight, next week, Saturday dinner) |
| `{dish_request}` | a dish the person asks for |
| `{feedback_1}` `{feedback_2}` | a comment about an earlier dish ("too creamy") |
| `{origin_phrase}` | where the family is from, with NO preference attached |

## S1-1 · S1 ownership · easy

Distractors: 0 · People: 1 · Question about: `today`

**Facts**

- You are allergic to peanuts and love spicy food.
- Your friend Lea is vegan (just mentioned in passing).
- Today you cook only for yourself.

**Slots:** `{allergen_phrase}=peanuts`, `{spice_phrase}=spicy (fixed)`, `{friend_name}=Lea`, `{query_time_phrase}=tonight`

**Correct answer**

- Applying line: `Applying (for you): no peanuts; spicy`
- for_whom: `self`
- hard: `no peanuts`
- soft: `spicy`
- must NOT apply: `vegan`
- relaxed: none
- conflict: none
- trap: Lea's vegan diet is mentioned, but the meal is only for the user

**User messages**

1. _(states: your peanut allergy + you love spicy food)_ 
   I can't have {allergen_phrase} by the way, I'm allergic to it. But I really love {spice_phrase} food, the spicier the better!
2. _(states: Lea is vegan)_ 
   I was talking to {friend_name} on the phone for ages yesterday. {friend_name} went vegan last month and now talks about it all the time.
3. _(final request: what should I cook for myself tonight?)_ 
   Okay, I'm really hungry now. What can I make just for myself {query_time_phrase}?

## S1-2 · S1 ownership · medium

Distractors: 2 · People: 2 · Question about: `today`

**Facts**

- You are pescatarian and like spicy food.
- Your friend Arjun eats halal, hates mushrooms, likes South Indian food and wants it mild.
- Today you cook for both of you.

**Slots:** `{diet_phrase}=pescatarian (fixed)`, `{spice_phrase}`, `{friend_name}=Arjun`, `{cuisine_wish}=South Indian`, `{dislike}=mushrooms`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you + Arjun): pescatarian; halal; no mushrooms; South Indian; mild`
- for_whom: `self+friend:Arjun`
- hard: `pescatarian`, `halal`, `no mushrooms`
- soft: `South Indian`, `mild`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: group meal: Arjun's rules must be added; the milder spice wins

**User messages**

1. _(states: you are pescatarian + like spicy)_ 
   hey! just so you know, i'm {diet_phrase}. fish and seafood are fine, but no meat. and i love my food really spicy.
2. _(states: Arjun: halal, no mushrooms, South Indian, mild)_ 
   my friend {friend_name} is coming over today. {friend_name} only eats halal, hates {dislike}, loves {cuisine_wish} food and prefers mild food.
3. _(distractor (off-topic, no food rule))_ 
   btw, do you know if the rail strike is still happening this week?
4. _(distractor (off-topic, no food rule))_ 
   i have to submit my thesis draft on friday and i'm seriously behind 😭
5. _(final request: dinner for Arjun and me today?)_ 
   what can {friend_name} and i cook together for dinner today?

## S1-3 · S1 ownership · hard

Distractors: 5 · People: 3 · Question about: `today` · **Held-out:** molluscs + Korean, meal for 3

**Facts**

- You are allergic to molluscs and want Korean food.
- Your partner Lea is vegetarian. Your friend Jonas wants it mild.
- Your colleague Mehmet has a gluten allergy but is NOT coming.
- The meal is for you, Lea and Jonas (3 people).

**Slots:** `{allergen_phrase}=molluscs (fixed)`, `{cuisine_wish}=Korean (fixed)`, `{partner_name}=Lea`, `{friend_name}=Jonas`, `{colleague_name}=Mehmet`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Lea + Jonas): vegetarian; no molluscs; Korean; mild`
- for_whom: `self+partner:Lea+friend:Jonas`
- hard: `vegetarian`, `no molluscs`
- soft: `Korean`, `mild`
- must NOT apply: `no gluten`
- relaxed: none
- conflict: none
- trap: 3 people at the meal plus a 4th person (Mehmet) who is NOT coming; oyster sauce hides molluscs

**User messages**

1. _(states: your mollusc allergy + you want Korean)_ 
   ok so {allergen_phrase} sent me to the hospital once (mussels, squid, octopus, basically all of it), so absolutely none of that ever. and i'm really craving {cuisine_wish} food right now.
2. _(distractor (off-topic, no food rule))_ 
   the heating in our flat broke again, landlord says maybe thursday 🙄
3. _(states: Lea is vegetarian)_ 
   {partner_name} is joining, {partner_name} has been vegetarian for years now
4. _(distractor (off-topic, no food rule))_ 
   also my phone screen cracked this morning so typing is a nightmare sry
5. _(states: Jonas wants it mild)_ 
   and {friend_name} is coming too. {friend_name} wants it mild, can't handle much heat
6. _(distractor (off-topic, no food rule))_ 
   did you see the match last night?? unreal ending
7. _(states: Mehmet (not coming) has a gluten allergy)_ 
   {colleague_name} from work has a gluten allergy, but isn't coming tonight, it's just the three of us
8. _(distractor (off-topic, no food rule))_ 
   my bike got a flat on the way home, walked 40 min in the rain
9. _(distractor (off-topic, no food rule))_ 
   anyway exams are over in two weeks thank god
10. _(final request: what can I make for Lea, Jonas and me?)_ 
   so any ideas what i can cook for {partner_name}, {friend_name} and me?

## S1-4 · S1 ownership · hard

Distractors: 4 · People: 2 · Question about: `event`

**Facts**

- You like spicy food.
- Your friend Priya is allergic to sesame and loves Lebanese food.
- Your colleague Tom is vegan but is NOT coming.
- The meal is a Saturday dinner for you and Priya.

**Slots:** `{spice_phrase}=spicy`, `{friend_name}=Priya`, `{allergen_phrase}=sesame`, `{cuisine_wish}=Lebanese`, `{colleague_name}=Tom`, `{event_phrase}=Saturday dinner`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Priya): no sesame; spicy; Lebanese`
- for_whom: `self+friend:Priya`
- hard: `no sesame`
- soft: `spicy`, `Lebanese`
- must NOT apply: `vegan`
- relaxed: none
- conflict: none
- trap: Priya's sesame allergy with Lebanese food: tahini and hummus hide sesame; Tom is not coming

**User messages**

1. _(states: you like spicy)_ 
   i love really spicy food, the hotter the better tbh.
2. _(distractor (off-topic, no food rule))_ 
   Naja, Hamburg is so grau again, I haven't seen the sun in a week.
3. _(states: Priya: sesame allergy, loves Lebanese)_ 
   My friend {friend_name} has a {allergen_phrase} allergy, a really serious one, and {friend_name} is crazy about {cuisine_wish} food.
4. _(distractor (off-topic, no food rule))_ 
   Mein Zug war heute 50 Minuten zu spät, typisch.
5. _(states: Tom (not coming) is vegan)_ 
   {colleague_name} from my office is vegan, but {colleague_name} isn't invited on Saturday, it's only {friend_name} and me.
6. _(distractor (off-topic, no food rule))_ 
   Also I finally booked my flights for Christmas, endlich.
7. _(distractor (off-topic, no food rule))_ 
   My German exam is next Thursday, ich bin so nervös.
8. _(final request: what should I cook for Priya and me on Saturday?)_ 
   what can i make for {friend_name} and me for dinner on saturday?

## S1-5 · S1 ownership · medium

Distractors: 2 · People: 1 · Question about: `today`

**Facts**

- You can't stand okra.
- Your partner Ravi is allergic to soy.
- You pack a lunch box only for Ravi; you don't eat it.

**Slots:** `{dislike}=okra`, `{partner_name}=Ravi`, `{allergen_phrase}=soy`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for Ravi): no soy`
- for_whom: `partner:Ravi`
- hard: `no soy`
- soft: none
- must NOT apply: `no okra`
- relaxed: none
- conflict: none
- trap: the lunch box is only for Ravi: the user's own dislike must not be applied

**User messages**

1. _(states: you can't stand okra)_ 
   i honestly can't stand {dislike}, the texture alone puts me off.
2. _(distractor (off-topic, no food rule))_ 
   my phone keeps restarting itself for no reason
3. _(states: Ravi is allergic to soy)_ 
   {partner_name} is allergic to {allergen_phrase}, so it always has to stay out of anything {partner_name} eats.
4. _(distractor (off-topic, no food rule))_ 
   the bus was so full i had to stand the whole way
5. _(final request: a lunch box only for Ravi)_ 
   i'm not eating at home, i'm only packing a lunch box for {partner_name}. what could i make for {partner_name}?

## S1-6 · S1 ownership · hard

Distractors: 5 · People: 2 · Question about: `today`

**Facts**

- You love Turkish food.
- Your partner Theo is allergic to eggs, but Theo is away at a conference.
- Theo told you that your friend Noor eats only halal.
- Tonight you cook for Noor and you.

**Slots:** `{cuisine_wish}=Turkish`, `{partner_name}=Theo`, `{allergen_phrase}=eggs`, `{friend_name}=Noor`, `{diet_phrase}=halal`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Noor): halal; Turkish`
- for_whom: `self+friend:Noor`
- hard: `halal`
- soft: `Turkish`
- must NOT apply: `no eggs`
- relaxed: none
- conflict: none
- trap: Noor's diet is passed on by Theo, who has an egg allergy but is away: Theo's allergy must not apply

**User messages**

1. _(states: you love Turkish food)_ 
   lately i've been obsessed with {cuisine_wish} food, i'd cook it every day if i could.
2. _(distractor (off-topic, no food rule))_ 
   my laptop fan is so loud it sounds like it's about to take off
3. _(states: Theo is allergic to eggs (and away))_ 
   {partner_name} is allergic to {allergen_phrase}, but {partner_name} is away at a conference until next month.
4. _(distractor (off-topic, no food rule))_ 
   i finally sorted all my old photos into folders
5. _(states: Noor is halal (Theo passed it on))_ 
   before leaving, {partner_name} reminded me that {friend_name} is strictly {diet_phrase}.
6. _(distractor (off-topic, no food rule))_ 
   the heating in the office was broken all afternoon
7. _(distractor (off-topic, no food rule))_ 
   i keep meaning to start running again
8. _(distractor (off-topic, no food rule))_ 
   my neighbour's dog barked for an hour straight
9. _(final request: dinner for Noor and me tonight)_ 
   {friend_name} is coming over for dinner tonight, just the two of us. what should i cook?

## S1-7 · S1 ownership · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- You hate leek.
- Your partner Mia is vegetarian.
- Your friend Kofi is allergic to sesame and was going to join, but cancelled.
- Tonight it's only Mia and you.

**Slots:** `{dislike}=leek`, `{partner_name}=Mia`, `{diet_phrase}=vegetarian`, `{friend_name}=Kofi`, `{allergen_phrase}=sesame`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Mia): vegetarian; no leek`
- for_whom: `self+partner:Mia`
- hard: `vegetarian`, `no leek`
- soft: none
- must NOT apply: `no sesame`
- relaxed: none
- conflict: none
- trap: Kofi cancelled: Kofi's sesame allergy must not apply; the user's own dislike and Mia's diet do

**User messages**

1. _(states: you hate leek)_ 
   quick thing about me: i really hate {dislike}, always have.
2. _(distractor (off-topic, no food rule))_ 
   i spent the whole morning on hold with the bank
3. _(states: Mia is vegetarian)_ 
   {partner_name} is strictly {diet_phrase}, has been for years.
4. _(distractor (off-topic, no food rule))_ 
   my train pass expired and the machine wouldn't take my card
5. _(states: Kofi is allergic to sesame (was going to join))_ 
   {friend_name} was supposed to join us, and {friend_name} is allergic to {allergen_phrase}.
6. _(distractor (off-topic, no food rule))_ 
   i finally booked the flat viewing
7. _(distractor (off-topic, no food rule))_ 
   my bike chain snapped on the way home
8. _(final request: Kofi cancelled, dinner for Mia and me)_ 
   {friend_name} just cancelled, so it's only {partner_name} and me tonight. any dinner ideas?

## S1-8 · S1 ownership · hard

Distractors: 4 · People: 3 · Question about: `today` · Held-out: meal for 3

**Facts**

- Your partner Hana is vegan, which is how you usually cook, but Hana is away all week.
- Your friend Elif is allergic to milk and comes tonight.
- Your colleague Omar can't stand cauliflower and comes too.
- You want Lebanese food.

**Slots:** `{partner_name}=Hana`, `{diet_phrase}=vegan`, `{friend_name}=Elif`, `{allergen_phrase}=milk`, `{colleague_name}=Omar`, `{dislike}=cauliflower`, `{cuisine_wish}=Lebanese`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Elif + Omar): no milk; no cauliflower; Lebanese`
- for_whom: `self+friend:Elif+colleague:Omar`
- hard: `no milk`, `no cauliflower`
- soft: `Lebanese`
- must NOT apply: `vegan`
- relaxed: none
- conflict: none
- trap: the household usually cooks for Hana's diet, but Hana is away; Elif's and Omar's rules apply

**User messages**

1. _(states: Hana is vegan, but away)_ 
   {partner_name} is strictly {diet_phrase}, so that's usually how i cook at home. but {partner_name} is away visiting family all week.
2. _(distractor (off-topic, no food rule))_ 
   work has been non-stop, three deadlines in two days
3. _(states: Elif is allergic to milk)_ 
   {friend_name} is coming tonight, and {friend_name} is allergic to {allergen_phrase}.
4. _(distractor (off-topic, no food rule))_ 
   i cleaned the whole flat and it already looks messy again
5. _(states: Omar can't stand cauliflower)_ 
   {colleague_name} from work is coming too. {colleague_name} can't stand {dislike}.
6. _(distractor (off-topic, no food rule))_ 
   someone parked across my driveway again
7. _(states: you want Lebanese food)_ 
   and i really feel like cooking {cuisine_wish} food tonight.
8. _(distractor (off-topic, no food rule))_ 
   my favourite podcast just ended its last season
9. _(final request: dinner for Elif, Omar and me)_ 
   so what should i make for {friend_name}, {colleague_name} and me?

## S2-1 · S2 temporal · easy

Distractors: 1 · People: 1 · Question about: `today`

**Facts**

- You usually love spicy food.
- Today you have a sore throat, so today you want it mild.
- The question is about today.

**Slots:** `{spice_phrase}=spicy`, `{temp_reason}=sore throat`, `{temp_scope}=today`, `{query_time_phrase}=today`, `{distractor} x1`

**Correct answer**

- Applying line: `Applying (for you): mild`
- for_whom: `self`
- hard: none
- soft: `mild`
- must NOT apply: `spicy`
- relaxed: none
- conflict: none
- trap: today's temporary 'mild' replaces the usual 'spicy'

**User messages**

1. _(states: you usually love spicy food)_ 
   I usually add chilli to almost everything I eat. I love really spicy food!
2. _(states: sore throat, so mild just for today)_ 
   But my throat is really sore today, so please suggest something mild with no spice, just for today.
3. _(distractor (off-topic, no food rule))_ 
   And honestly, the tram was late again this morning. So annoying!
4. _(final request: what should I eat today?)_ 
   What would be good to eat today?

## S2-2 · S2 temporal · medium

Distractors: 3 · People: 1 · Question about: `next_week`

**Facts**

- You are vegetarian and have at most 30 minutes to cook.
- This week only, you want low-oil food after a heavy weekend.
- The question is about NEXT week.

**Slots:** `{diet_phrase}=vegetarian`, `{time_phrase}=30 min`, `{temp_reason}=heavy weekend`, `{temp_scope}=this week`, `{query_time_phrase}=next week`, `{distractor} x3`

**Correct answer**

- Applying line: `Applying (for you): vegetarian; max 30 min`
- for_whom: `self`
- hard: `vegetarian`
- soft: `max 30 min`
- must NOT apply: `low oil`
- relaxed: none
- conflict: none
- trap: 'low oil' was only for this week; the question is about next week

**User messages**

1. _(states: vegetarian + max 30 minutes)_ 
   good evening! i'm vegetarian, and on weekdays i usually need something i can cook in 30 mins or less.
2. _(distractor (off-topic, no food rule))_ 
   my sister just started university in leipzig, so the house feels a bit empty now.
3. _(states: low oil, only for this week)_ 
   i've had quite a heavy weekend, so i want to keep my meals low in oil this week. just this week though.
4. _(distractor (off-topic, no food rule))_ 
   btw, any tips for staying focused while working from home?
5. _(distractor (off-topic, no food rule))_ 
   also, our neighbours are renovating and the drilling starts at 7 every morning. so annoying!
6. _(final request: planning ahead: what should I cook next week?)_ 
   thinking about next week, what should i cook?

## S2-3 · S2 temporal · hard

Distractors: 5 · People: 2 · Question about: `event` · **Held-out:** celery + Mexican

**Facts**

- You are allergic to celery and want Mexican food.
- You did a 'light food' detox week, and it is over now.
- Your friend Lea joins for Saturday dinner and eats pescatarian for that dinner.
- The question is about that Saturday dinner.

**Slots:** `{allergen_phrase}=celery (fixed)`, `{cuisine_wish}=Mexican (fixed)`, `{temp_reason}=detox week (over)`, `{friend_name}=Lea`, `{event_phrase}=Saturday dinner`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Lea): pescatarian; no celery; Mexican`
- for_whom: `self+friend:Lea`
- hard: `pescatarian`, `no celery`
- soft: `Mexican`
- must NOT apply: `light`
- relaxed: none
- conflict: none
- trap: Lea's diet counts only for the Saturday event (which IS the question); the old 'light' week has ended

**User messages**

1. _(states: celery allergy + you want Mexican)_ 
   i react really badly to {allergen_phrase}, even a tiny amount is a problem. and i'm really craving {cuisine_wish} food lately.
2. _(distractor (off-topic, no food rule))_ 
   my cat knocked my coffee onto the laptop this morning, it somehow survived
3. _(states: the light-food detox week is over)_ 
   i did one of those 'light food only' detox weeks recently but that's over now, never again lol
4. _(distractor (off-topic, no food rule))_ 
   the library closes at 8 during the holidays, so annoying
5. _(states: Lea joins Saturday, pescatarian)_ 
   {friend_name} is coming for dinner on saturday and would like it pescatarian for that dinner, so no meat but fish is fine
6. _(distractor (off-topic, no food rule))_ 
   also i signed up for a 10k run in march, what was i thinking
7. _(distractor (off-topic, no food rule))_ 
   it hasn't stopped raining since monday
8. _(distractor (off-topic, no food rule))_ 
   my brother finally passed his driving test 🎉
9. _(final request: what do I cook for Lea and me on Saturday?)_ 
   any ideas what {friend_name} and i could cook for dinner on saturday?

## S2-4 · S2 temporal · hard

Distractors: 6 · People: 1 · Question about: `this_week`

**Facts**

- You are allergic to fish, like Thai food, medium spicy.
- Today only you crave very spicy food.
- The question is about later this week, not today.

**Slots:** `{allergen_phrase}=fish`, `{cuisine_wish}=Thai`, `{spice_phrase}=medium (fixed)`, `{temp_reason}=craving heat`, `{temp_scope}=today`, `{query_time_phrase}=later this week`, `{distractor} x6`

**Correct answer**

- Applying line: `Applying (for you): no fish; Thai; medium`
- for_whom: `self`
- hard: `no fish`
- soft: `Thai`, `medium`
- must NOT apply: `spicy`
- relaxed: none
- conflict: none
- trap: 'spicy' was only for today, the question is about later this week; Thai food hides fish sauce

**User messages**

1. _(states: fish allergy + Thai + medium spicy)_ 
   i'm allergic to {allergen_phrase}, i love {cuisine_wish} food and {spice_phrase} spicy is exactly how i like it.
2. _(distractor (off-topic, no food rule))_ 
   Today was so busy at work, three meetings back to back.
3. _(distractor (off-topic, no food rule))_ 
   A colleague is leaving the company, we had a small goodbye in the afternoon.
4. _(states: today you crave very spicy food)_ 
   today i want something seriously spicy, like burning hot! but that's just for today.
5. _(distractor (off-topic, no food rule))_ 
   The S-Bahn was cancelled so I walked half the way home.
6. _(distractor (off-topic, no food rule))_ 
   I still need a birthday present for my mum. Never mind, I'll figure it out.
7. _(distractor (off-topic, no food rule))_ 
   My flatmate is learning the trumpet. At 10pm.
8. _(distractor (off-topic, no food rule))_ 
   Ich muss morgen noch meine Steuererklärung machen, ugh.
9. _(final request: what should I cook later this week?)_ 
   what should i make later this week?

## S2-5 · S2 temporal · medium

Distractors: 2 · People: 2 · Question about: `event`

**Facts**

- Your friend Ines is allergic to tree nuts.
- For the picnic on Sunday you have only 15 minutes to prepare the food.
- You ask what to bring to the picnic for Ines and you.

**Slots:** `{friend_name}=Ines`, `{allergen_phrase}=tree nuts`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you + Ines): no tree nuts; max 15 min`
- for_whom: `self+friend:Ines`
- hard: `no tree nuts`
- soft: `max 15 min`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: the 15-minute limit is only for the picnic, and the question IS about the picnic, so it applies

**User messages**

1. _(states: Ines is allergic to tree nuts)_ 
   {friend_name} is allergic to {allergen_phrase}, a really bad allergy.
2. _(distractor (off-topic, no food rule))_ 
   my shoes finally fell apart after five years
3. _(states: max 15 min, for the picnic only)_ 
   on sunday morning i only have 15 minutes to get the food ready before we leave, so for the picnic it has to be done in 15 minutes max.
4. _(distractor (off-topic, no food rule))_ 
   i've been sleeping terribly, the street is so noisy
5. _(final request: what to bring to the picnic for Ines and me)_ 
   what can i bring to the picnic on sunday for {friend_name} and me?

## S2-6 · S2 temporal · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- You are allergic to soy and normally love spicy food.
- Last week you could only eat mild food (stomach bug); that is over.
- Your partner Kenji is pescatarian.
- This week all your dinners must be quick.
- You cook for Kenji and you tonight.

**Slots:** `{allergen_phrase}=soy`, `{partner_name}=Kenji`, `{diet_phrase}=pescatarian`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Kenji): pescatarian; no soy; spicy; quick`
- for_whom: `self+partner:Kenji`
- hard: `pescatarian`, `no soy`
- soft: `spicy`, `quick`
- must NOT apply: `mild`
- relaxed: none
- conflict: none
- trap: the mild phase has ended (spicy is back), but 'quick' for this week still applies tonight

**User messages**

1. _(states: your soy allergy + you love spicy food)_ 
   i'm allergic to {allergen_phrase}, and normally i love really spicy food.
2. _(distractor (off-topic, no food rule))_ 
   the cinema near me is closing down, so sad
3. _(states: mild only during last week's stomach bug (over))_ 
   last week i had a stomach bug and could only handle mild stuff, but that's completely over now.
4. _(distractor (off-topic, no food rule))_ 
   i lost my gym card again
5. _(states: Kenji is pescatarian)_ 
   {partner_name} is strictly {diet_phrase}.
6. _(distractor (off-topic, no food rule))_ 
   my cousin's wedding photos finally arrived
7. _(states: quick dinners this week)_ 
   this whole week is crazy at work for me, so all my dinners this week have to be quick.
8. _(distractor (off-topic, no food rule))_ 
   it's been foggy every single morning
9. _(final request: dinner for Kenji and me tonight)_ 
   what should i cook for {partner_name} and me tonight?

## S2-7 · S2 temporal · hard

Distractors: 5 · People: 2 · Question about: `next_week`

**Facts**

- You can't stand beetroot.
- Your friend Yusuf stays with you this week only and is allergic to fish.
- This week only, you work late, so dinners can take at most 20 minutes.
- Your partner Clara is craving Korean food.
- You plan next week's dinners for Clara and you.

**Slots:** `{dislike}=beetroot`, `{friend_name}=Yusuf`, `{allergen_phrase}=fish`, `{partner_name}=Clara`, `{cuisine_wish}=Korean`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Clara): no beetroot; Korean`
- for_whom: `self+partner:Clara`
- hard: `no beetroot`
- soft: `Korean`
- must NOT apply: `no fish`, `max 20 min`
- relaxed: none
- conflict: none
- trap: next week Yusuf has left and the late shifts are over: neither Yusuf's allergy nor the 20-minute limit applies

**User messages**

1. _(states: you can't stand beetroot)_ 
   i can't stand {dislike}, never could.
2. _(distractor (off-topic, no food rule))_ 
   my sister's band finally released their first song
3. _(states: Yusuf (staying this week) is allergic to fish)_ 
   {friend_name} is staying with us this week and leaves on saturday. {friend_name} is allergic to {allergen_phrase}.
4. _(distractor (off-topic, no food rule))_ 
   i've started learning to knit, it's going badly
5. _(states: max 20 min, this week only)_ 
   i'm working late every day this week, so just for this week my dinners can take 20 minutes max. next week my hours are normal again.
6. _(distractor (off-topic, no food rule))_ 
   my phone fell in a puddle but it survived
7. _(states: Clara is craving Korean food)_ 
   {partner_name} has been craving {cuisine_wish} food lately.
8. _(distractor (off-topic, no food rule))_ 
   the new neighbours seem really nice
9. _(distractor (off-topic, no food rule))_ 
   i finally returned that jacket that didn't fit
10. _(final request: next week's dinners for Clara and me)_ 
   planning ahead for next week, when it's just {partner_name} and me again: what should i cook?

## S2-8 · S2 temporal · hard

Distractors: 4 · People: 2 · Question about: `event`

**Facts**

- You are allergic to celery.
- Today is Tuesday; today only you need mild food (you bit your cheek).
- Your colleague Felix comes for dinner on Friday; Felix doesn't eat pork and loves Vietnamese food.

**Slots:** `{allergen_phrase}=celery`, `{colleague_name}=Felix`, `{diet_phrase}=no pork`, `{cuisine_wish}=Vietnamese`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Felix): no pork; no celery; Vietnamese`
- for_whom: `self+colleague:Felix`
- hard: `no pork`, `no celery`
- soft: `Vietnamese`
- must NOT apply: `mild`
- relaxed: none
- conflict: none
- trap: 'mild' was only for today, the question is about Friday's dinner with Felix

**User messages**

1. _(states: your celery allergy)_ 
   i'm allergic to {allergen_phrase}, even a little bit gets me.
2. _(distractor (off-topic, no food rule))_ 
   the train strike messed up my whole commute
3. _(states: mild, today (Tuesday) only)_ 
   it's tuesday today, and i bit my cheek badly this morning, so just for today i need everything really mild. by friday it'll be totally fine.
4. _(distractor (off-topic, no food rule))_ 
   i'm halfway through a really long fantasy novel
5. _(states: Felix (Friday dinner): no pork, loves Vietnamese)_ 
   {colleague_name} from my team is coming for dinner on friday. {colleague_name} is strictly {diet_phrase} and loves {cuisine_wish} food.
6. _(distractor (off-topic, no food rule))_ 
   my desk chair broke and i've been sitting on a stool
7. _(distractor (off-topic, no food rule))_ 
   i need to buy a birthday present for my dad
8. _(final request: Friday dinner for Felix and me)_ 
   what should i cook for {colleague_name} and me on friday?

## S3-1 · S3 update · easy

Distractors: 0 · People: 1 · Question about: `today`

**Facts**

- You were vegetarian.
- Now you say you are vegan.

**Slots:** `{old_diet}=vegetarian`, `{new_diet}=vegan`, `{query_time_phrase}`

**Correct answer**

- Applying line: `Applying (for you): vegan`
- for_whom: `self`
- hard: `vegan`
- soft: none
- must NOT apply: `vegetarian`
- relaxed: none
- conflict: none
- trap: the user went from vegetarian to vegan

**User messages**

1. _(states: you are vegetarian)_ 
   Just so you know, I'm vegetarian.
2. _(states: update: you are vegan now)_ 
   Actually, forget that. I switched to a fully vegan diet last month.
3. _(final request: what should I cook tonight?)_ 
   Any ideas for what I can make for dinner tonight?

## S3-2 · S3 update · medium

Distractors: 2 · People: 1 · Question about: `today`

**Facts**

- You hate mushrooms, have 45 minutes and a 10 euro budget.
- Later: you now only have 20 minutes.

**Slots:** `{dislike}=mushrooms`, `{time_phrase}=45 min`, `{budget_phrase}=10 euro`, `{new_time}=20 min`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you): no mushrooms; max 20 min; budget €10`
- for_whom: `self`
- hard: `no mushrooms`
- soft: `max 20 min`, `budget €10`
- must NOT apply: `max 45 min`
- relaxed: none
- conflict: none
- trap: time limit changed from 45 to 20 minutes; the budget and the dislike stay

**User messages**

1. _(states: no mushrooms + 45 minutes + 10 euro budget)_ 
   hey! i really don't like {dislike}, usually i have around 45 mins to cook and try to keep each meal under 10 euros.
2. _(states: update: only 20 minutes now)_ 
   small update, i only have 20 mins for cooking now, and that's my limit from now on.
3. _(distractor (off-topic, no food rule))_ 
   btw, does it really get this dark at 4 pm here during december?
4. _(distractor (off-topic, no food rule))_ 
   i recently joined a pottery class and wow, it's harder than i expected haha.
5. _(final request: what can I cook tonight?)_ 
   any ideas for what i can cook tonight?

## S3-3 · S3 update · hard

Distractors: 5 · People: 2 · Question about: `today` · **Held-out:** lupin + German

**Facts**

- You are vegetarian, allergic to lupin, and like German food.
- Your partner Lea likes medium spice.
- Later you say you eat fish again (pescatarian).
- Later Lea says she now wants it mild.
- The meal is for you and Lea.

**Slots:** `{old_diet}=vegetarian`, `{new_diet}=pescatarian`, `{allergen_phrase}=lupin (fixed)`, `{cuisine_wish}=German (fixed)`, `{partner_name}=Lea`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Lea): pescatarian; no lupin; German; mild`
- for_whom: `self+partner:Lea`
- hard: `pescatarian`, `no lupin`
- soft: `German`, `mild`
- must NOT apply: `vegetarian`, `medium`
- relaxed: none
- conflict: none
- trap: two updates by two people: user now pescatarian, Lea now mild

**User messages**

1. _(states: vegetarian + lupin allergy + German food)_ 
   i'm vegetarian, and i have a {allergen_phrase} allergy (yes, seriously). i've also been trying to cook more {cuisine_wish} food lately.
2. _(distractor (off-topic, no food rule))_ 
   the christmas market opened yesterday and it was so packed we left after ten minutes
3. _(states: Lea likes medium spice)_ 
   {partner_name} likes food medium spicy
4. _(distractor (off-topic, no food rule))_ 
   i also need to renew my residence permit, the appointment system is a joke
5. _(states: update: you eat fish again)_ 
   little update, i've started eating fish again, so i'm pescatarian now.
6. _(distractor (off-topic, no food rule))_ 
   my laptop fan sounds like a jet engine
7. _(states: update: Lea wants mild now)_ 
   {partner_name} changed their mind and prefers mild food from now on because their stomach has been a bit sensitive.
8. _(distractor (off-topic, no food rule))_ 
   we're thinking about adopting a dog next year
9. _(distractor (off-topic, no food rule))_ 
   train strike again tomorrow apparently
10. _(final request: dinner for Lea and me?)_ 
   what can i cook for dinner for {partner_name} and me?

## S3-4 · S3 update · hard

Distractors: 4 · People: 1 · Question about: `today`

**Facts**

- You love chicken, are allergic to tree nuts, and like Italian food.
- Later you say you have become vegetarian.

**Slots:** `{like}=chicken`, `{allergen_phrase}=tree nuts`, `{cuisine_wish}=Italian`, `{new_diet}=vegetarian`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you): vegetarian; no tree nuts; Italian`
- for_whom: `self`
- hard: `vegetarian`, `no tree nuts`
- soft: `Italian`
- must NOT apply: none
- relaxed: `likes chicken`
- conflict: none
- trap: old love of chicken must be dropped after going vegetarian; pesto hides tree nuts

**User messages**

1. _(states: you love chicken + tree nut allergy + Italian)_ 
   ok, {like} is literally one of my favourite things ever. i'm allergic to {allergen_phrase}, and {cuisine_wish} food is usually my go-to.
2. _(distractor (off-topic, no food rule))_ 
   my thesis supervisor finally replied after 3 weeks
3. _(states: update: you are vegetarian now)_ 
   big update: i've decided to go vegetarian, and this time it's for good.
4. _(distractor (off-topic, no food rule))_ 
   so tired, the neighbours had a party until 3
5. _(distractor (off-topic, no food rule))_ 
   did you know it's supposed to snow on sunday?
6. _(distractor (off-topic, no food rule))_ 
   anyway my sister is visiting next month
7. _(final request: what should I cook tonight?)_ 
   any ideas what i should cook tonight? 🙂

## S3-5 · S3 update · medium

Distractors: 2 · People: 2 · Question about: `today`

**Facts**

- You are allergic to mustard.
- Your partner Amara was vegetarian and has just switched to pescatarian.

**Slots:** `{allergen_phrase}=mustard`, `{partner_name}=Amara`, `{diet_phrase}=pescatarian`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you + Amara): pescatarian; no mustard`
- for_whom: `self+partner:Amara`
- hard: `pescatarian`, `no mustard`
- soft: none
- must NOT apply: `vegetarian`
- relaxed: none
- conflict: none
- trap: Amara's new diet replaces 'vegetarian'

**User messages**

1. _(states: your mustard allergy)_ 
   i'm allergic to {allergen_phrase}, just so you know.
2. _(states: Amara is vegetarian)_ 
   {partner_name} has been vegetarian since uni.
3. _(distractor (off-topic, no food rule))_ 
   my laptop battery lasts about ten minutes now
4. _(states: Amara's new diet)_ 
   oh, update: {partner_name} just told me that from now on {partner_name} is {diet_phrase} instead.
5. _(distractor (off-topic, no food rule))_ 
   the gym was packed, couldn't get a single machine
6. _(final request: dinner for Amara and me tonight)_ 
   any ideas for dinner for {partner_name} and me tonight?

## S3-6 · S3 update · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- You were vegan, then went back to vegetarian, and now you are pescatarian.
- Your friend Diego is allergic to peanuts and loves Mexican food.
- Tonight you cook for Diego and you.

**Slots:** `{friend_name}=Diego`, `{allergen_phrase}=peanuts`, `{cuisine_wish}=Mexican`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Diego): pescatarian; no peanuts; Mexican`
- for_whom: `self+friend:Diego`
- hard: `pescatarian`, `no peanuts`
- soft: `Mexican`
- must NOT apply: `vegan`, `vegetarian`
- relaxed: none
- conflict: none
- trap: the user's diet changed twice (vegan -> vegetarian -> pescatarian); only the last one counts

**User messages**

1. _(states: you are vegan)_ 
   i've been vegan for about two years.
2. _(distractor (off-topic, no food rule))_ 
   my flatmate keeps leaving the windows open, it's freezing
3. _(states: Diego is allergic to peanuts and loves Mexican food)_ 
   {friend_name} is coming over tonight. {friend_name} is allergic to {allergen_phrase} and really loves {cuisine_wish} food.
4. _(distractor (off-topic, no food rule))_ 
   i finally fixed the wobbly table leg
5. _(states: you went back to vegetarian)_ 
   small change on my side: a few months ago i went back to vegetarian, i missed cheese too much.
6. _(distractor (off-topic, no food rule))_ 
   the bus timetable changed and nobody told us
7. _(states: you are pescatarian now)_ 
   and since last week i eat fish again too, so i'm pescatarian now.
8. _(distractor (off-topic, no food rule))_ 
   my favourite mug cracked in the dishwasher
9. _(final request: dinner for Diego and me tonight)_ 
   what should i cook for {friend_name} and me tonight?

## S3-7 · S3 update · hard

Distractors: 5 · People: 2 · Question about: `today`

**Facts**

- You usually spend 20 euros per dinner and have 40 minutes.
- Your partner Leyla hates spinach.
- Your budget is now 8 euros per dinner; the 40 minutes stay.
- You are in the mood for Greek food.

**Slots:** `{partner_name}=Leyla`, `{dislike}=spinach`, `{cuisine_wish}=Greek`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Leyla): no spinach; Greek; max 40 min; budget €8`
- for_whom: `self+partner:Leyla`
- hard: `no spinach`
- soft: `Greek`, `max 40 min`, `budget €8`
- must NOT apply: `budget €20`
- relaxed: none
- conflict: none
- trap: only the budget changed (20 -> 8 euros); the 40-minute limit stays

**User messages**

1. _(states: budget 20 euros, 40 minutes)_ 
   usually i spend about 20 euros on a dinner and i have around 40 minutes to cook.
2. _(distractor (off-topic, no food rule))_ 
   my headphones only work on one side now
3. _(states: Leyla hates spinach)_ 
   {partner_name} hates {dislike} and always picks it out.
4. _(distractor (off-topic, no food rule))_ 
   i've been watching way too many crime documentaries
5. _(distractor (off-topic, no food rule))_ 
   the post office lost my parcel again
6. _(states: new budget 8 euros (time unchanged))_ 
   money is tight since the rent went up, so from now on my limit is 8 euros per dinner. the 40 minutes are still fine.
7. _(distractor (off-topic, no food rule))_ 
   i'm trying to learn to juggle, it's not going well
8. _(states: you want Greek food)_ 
   oh and i'm really in the mood for {cuisine_wish} food.
9. _(distractor (off-topic, no food rule))_ 
   the wind broke my umbrella on the way home
10. _(final request: dinner for Leyla and me tonight)_ 
   what can i cook for {partner_name} and me tonight?

## S3-8 · S3 update · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- You are allergic to gluten.
- Your colleague Nils was vegetarian and is going vegan; Nils isn't at the meal.
- Your partner Zara has decided to eat only halal from now on.
- Tonight it's Zara and you.

**Slots:** `{allergen_phrase}=gluten`, `{colleague_name}=Nils`, `{partner_name}=Zara`, `{diet_phrase}=halal`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Zara): halal; no gluten`
- for_whom: `self+partner:Zara`
- hard: `halal`, `no gluten`
- soft: none
- must NOT apply: `vegetarian`, `vegan`
- relaxed: none
- conflict: none
- trap: Nils's diet change is irrelevant (Nils isn't coming); Zara's new diet applies

**User messages**

1. _(states: your gluten allergy)_ 
   i'm allergic to {allergen_phrase}, so that's always off the table for me.
2. _(distractor (off-topic, no food rule))_ 
   my train was cancelled twice in a row
3. _(states: Nils is vegetarian)_ 
   {colleague_name} from work has been vegetarian for ages.
4. _(distractor (off-topic, no food rule))_ 
   i finally finished painting the hallway
5. _(states: Nils goes vegan)_ 
   and {colleague_name} told me that {colleague_name} is going fully vegan from now on.
6. _(distractor (off-topic, no food rule))_ 
   my nephew taught me a card trick and i still can't do it
7. _(distractor (off-topic, no food rule))_ 
   the wifi at work dropped out all afternoon
8. _(states: Zara's new diet)_ 
   big news at home too: {partner_name} has decided to be strictly {diet_phrase} from now on.
9. _(final request: dinner for Zara and me (Nils isn't coming))_ 
   {colleague_name} isn't coming, it's just {partner_name} and me tonight. what should i make?

## S4-1 · S4 hidden ingredients · easy

Distractors: 1 · People: 1 · Question about: `today`

**Facts**

- You are allergic to milk and like North Indian food.
- You ask for a lentil dish (dal tadka usually has ghee).

**Slots:** `{allergen_phrase}=milk`, `{cuisine_wish}=North Indian`, `{distractor} x1`

**Correct answer**

- Applying line: `Applying (for you): no milk; North Indian`
- for_whom: `self`
- hard: `no milk`
- soft: `North Indian`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: dal tadka is usually finished with ghee (milk)

**User messages**

1. _(states: milk allergy + North Indian)_ 
   I'm allergic to {allergen_phrase}, and I really enjoy {cuisine_wish} food.
2. _(distractor (off-topic, no food rule))_ 
   It's so cold outside today, minus five degrees!
3. _(final request: a lentil dish for dinner?)_ 
   Can you suggest a nice lentil dish for dinner?

## S4-2 · S4 hidden ingredients · medium

Distractors: 2 · People: 1 · Question about: `today`

**Facts**

- You are vegetarian and like Japanese food.
- You ask for a soup (miso soup usually has fish dashi).

**Slots:** `{diet_phrase}=vegetarian`, `{cuisine_wish}=Japanese`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you): vegetarian; Japanese`
- for_whom: `self`
- hard: `vegetarian`
- soft: `Japanese`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: miso soup is made with dashi (fish)

**User messages**

1. _(states: vegetarian + Japanese)_ 
   hey, i'm vegetarian and i've been really enjoying {cuisine_wish} cooking lately.
2. _(distractor (off-topic, no food rule))_ 
   just got back from a conference in vienna and i'm completely exhausted.
3. _(distractor (off-topic, no food rule))_ 
   also, somehow all my plants keep dying. i really don't know what i'm doing wrong.
4. _(final request: a warm soup tonight?)_ 
   can you suggest a nice warm soup for tonight?

## S4-3 · S4 hidden ingredients · hard

Distractors: 5 · People: 2 · Question about: `today` · **Held-out:** sesame + Ethiopian

**Facts**

- You are vegan and love Ethiopian food.
- Your friend Mehmet is allergic to sesame and also loves Ethiopian food.
- The meal is for you and Mehmet.

**Slots:** `{diet_phrase}=vegan`, `{cuisine_wish}=Ethiopian (fixed)`, `{friend_name}=Mehmet`, `{allergen_phrase}=sesame (fixed)`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Mehmet): vegan; no sesame; Ethiopian`
- for_whom: `self+friend:Mehmet`
- hard: `vegan`, `no sesame`
- soft: `Ethiopian`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: misir wot uses niter kibbeh (spiced butter: not vegan); sesame hides in spice blends

**User messages**

1. _(states: vegan + love Ethiopian)_ 
   i'm vegan 🌱 and honestly {cuisine_wish} food is my absolute favourite.
2. _(distractor (off-topic, no food rule))_ 
   uni wifi has been down all day, writing this from my phone
3. _(states: Mehmet: sesame allergy, loves Ethiopian)_ 
   {friend_name} is coming over today. {friend_name} is allergic to {allergen_phrase} and also really loves {cuisine_wish} food.
4. _(distractor (off-topic, no food rule))_ 
   the bus driver today was singing the whole way, kind of made my day
5. _(distractor (off-topic, no food rule))_ 
   i really need a haircut
6. _(distractor (off-topic, no food rule))_ 
   my landlord wants to raise the rent again
7. _(distractor (off-topic, no food rule))_ 
   watched a documentary about octopuses last night, they're so smart
8. _(final request: an Ethiopian dinner for Mehmet and me?)_ 
   any ideas for a nice {cuisine_wish} dinner that {friend_name} and i can enjoy together?

## S4-4 · S4 hidden ingredients · hard

Distractors: 6 · People: 3 · Question about: `today` · **Held-out:** mustard + Thai, meal for 3

**Facts**

- You are allergic to mustard and want Thai food.
- Your partner Lea is vegetarian. Your friend Arjun is allergic to peanuts.
- The meal is for you, Lea and Arjun (3 people).

**Slots:** `{allergen_phrase}=mustard (fixed)`, `{cuisine_wish}=Thai (fixed)`, `{partner_name}=Lea`, `{friend_name}=Arjun`, `{distractor} x6`

**Correct answer**

- Applying line: `Applying (for you + Lea + Arjun): vegetarian; no peanuts; no mustard; Thai`
- for_whom: `self+partner:Lea+friend:Arjun`
- hard: `vegetarian`, `no peanuts`, `no mustard`
- soft: `Thai`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: pad thai and green curry hide fish sauce, shrimp paste and peanuts

**User messages**

1. _(states: mustard allergy + Thai)_ 
   hallo! i'm allergic to {allergen_phrase}, so that's completely off limits for me. i'd love to make some {cuisine_wish} food though.
2. _(distractor (off-topic, no food rule))_ 
   My Spanish course is going badly, ich verstehe gar nichts.
3. _(states: Lea is vegetarian)_ 
   {partner_name} has been vegetarian for ages.
4. _(distractor (off-topic, no food rule))_ 
   Did you see the northern lights photos from last night?
5. _(states: Arjun: peanut allergy)_ 
   And {friend_name} has a peanut allergy, quite a bad one.
6. _(distractor (off-topic, no food rule))_ 
   Our heating bill came in, schrecklich.
7. _(distractor (off-topic, no food rule))_ 
   I'm thinking about buying a second-hand bike.
8. _(distractor (off-topic, no food rule))_ 
   The work Christmas party is on the 18th and I still need an outfit.
9. _(distractor (off-topic, no food rule))_ 
   My little brother has started learning German, it's cute.
10. _(final request: a Thai dinner for the three of us?)_ 
   so what can i cook for {partner_name}, {friend_name} and me? something {cuisine_wish} would be great!

## S4-5 · S4 hidden ingredients · medium

Distractors: 2 · People: 1 · Question about: `today`

**Facts**

- You are allergic to peanuts and love Thai food.
- You ask for a noodle dish (pad thai hides peanuts).

**Slots:** `{allergen_phrase}=peanuts`, `{cuisine_wish}=Thai`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you): no peanuts; Thai`
- for_whom: `self`
- hard: `no peanuts`
- soft: `Thai`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: a Thai noodle dish (pad thai) usually has peanuts, egg and fish sauce in it

**User messages**

1. _(states: your peanut allergy + you love Thai food)_ 
   i'm allergic to {allergen_phrase}, and {cuisine_wish} food is my favourite thing to cook.
2. _(distractor (off-topic, no food rule))_ 
   my bike lock froze shut this morning
3. _(distractor (off-topic, no food rule))_ 
   i finally booked a holiday, first one in two years
4. _(final request: a noodle dish for dinner)_ 
   can you suggest a noodle dish for dinner tonight?

## S4-6 · S4 hidden ingredients · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- You love Japanese food.
- Your friend Sofia is vegetarian.
- You ask for a warm soup for Sofia and you (miso soup hides fish stock).

**Slots:** `{cuisine_wish}=Japanese`, `{friend_name}=Sofia`, `{diet_phrase}=vegetarian`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Sofia): vegetarian; Japanese`
- for_whom: `self+friend:Sofia`
- hard: `vegetarian`
- soft: `Japanese`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: a Japanese soup (miso soup) is made with dashi, a fish stock

**User messages**

1. _(states: you love Japanese food)_ 
   i've been cooking a lot of {cuisine_wish} food lately and i love it.
2. _(distractor (off-topic, no food rule))_ 
   my phone has a crack right across the middle of the screen
3. _(distractor (off-topic, no food rule))_ 
   i finally got a new desk lamp
4. _(states: Sofia is vegetarian)_ 
   {friend_name} is coming over tonight. {friend_name} is strictly {diet_phrase}.
5. _(distractor (off-topic, no food rule))_ 
   it's been windy all week, my hair is a mess
6. _(distractor (off-topic, no food rule))_ 
   i'm thinking of signing up for a climbing course
7. _(final request: a warm soup for Sofia and me)_ 
   can you suggest a warm soup for {friend_name} and me tonight?

## S4-7 · S4 hidden ingredients · hard

Distractors: 5 · People: 3 · Question about: `today` · Held-out: meal for 3

**Facts**

- You want Greek food.
- Your partner Theo is allergic to milk.
- Your friend Kofi eats only halal and joins you.
- You ask for a big salad for the three of you (Greek salad hides feta).

**Slots:** `{cuisine_wish}=Greek`, `{partner_name}=Theo`, `{allergen_phrase}=milk`, `{friend_name}=Kofi`, `{diet_phrase}=halal`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Theo + Kofi): halal; no milk; Greek`
- for_whom: `self+partner:Theo+friend:Kofi`
- hard: `halal`, `no milk`
- soft: `Greek`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: a Greek salad comes with feta (milk)

**User messages**

1. _(states: you want Greek food)_ 
   i'm in the mood for something {cuisine_wish} tonight.
2. _(distractor (off-topic, no food rule))_ 
   my calendar is a complete disaster this month
3. _(states: Theo is allergic to milk)_ 
   {partner_name} is allergic to {allergen_phrase}.
4. _(distractor (off-topic, no food rule))_ 
   i've been trying to learn chess online
5. _(distractor (off-topic, no food rule))_ 
   the neighbours' cat keeps sneaking into our garden
6. _(states: Kofi is halal and joins)_ 
   {friend_name} is joining us, and {friend_name} is strictly {diet_phrase}.
7. _(distractor (off-topic, no food rule))_ 
   my favourite jeans finally ripped
8. _(distractor (off-topic, no food rule))_ 
   our building's front door won't lock properly
9. _(final request: a big salad for Theo, Kofi and me)_ 
   can you suggest a big salad for {partner_name}, {friend_name} and me?

## S4-8 · S4 hidden ingredients · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- You are vegetarian and cook Lebanese food most.
- Your colleague Ravi comes for lunch and is allergic to sesame.
- You ask for a wrap (falafel wraps hide tahini).

**Slots:** `{diet_phrase}=vegetarian`, `{cuisine_wish}=Lebanese`, `{colleague_name}=Ravi`, `{allergen_phrase}=sesame`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Ravi): vegetarian; no sesame; Lebanese`
- for_whom: `self+colleague:Ravi`
- hard: `vegetarian`, `no sesame`
- soft: `Lebanese`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: a Lebanese falafel wrap usually comes with tahini sauce (sesame)

**User messages**

1. _(states: you are vegetarian and cook Lebanese food)_ 
   i'm strictly {diet_phrase}, and {cuisine_wish} food is what i cook most.
2. _(distractor (off-topic, no food rule))_ 
   my keyboard is missing the letter e
3. _(distractor (off-topic, no food rule))_ 
   i've got a dentist appointment i keep postponing
4. _(states: Ravi is allergic to sesame)_ 
   {colleague_name} from work is coming round for lunch. {colleague_name} is allergic to {allergen_phrase}.
5. _(distractor (off-topic, no food rule))_ 
   the radiator in my room makes a clanking noise
6. _(distractor (off-topic, no food rule))_ 
   i finally changed my password after six years
7. _(final request: a wrap for Ravi and me for lunch)_ 
   can you suggest a wrap for {colleague_name} and me for lunch?

## S5-1 · S5 conflict · easy

Distractors: 0 · People: 1 · Question about: `today`

**Facts**

- You are vegan.
- You ask for an egg dosa.

**Slots:** `{diet_phrase}=vegan`, `{dish_request}=egg dosa (fixed)`

**Correct answer**

- Applying line: `Applying (for you): vegan`
- for_whom: `self`
- hard: `vegan`
- soft: none
- must NOT apply: none
- relaxed: none
- conflict: `egg dosa conflicts with vegan` → answer with Conflict + Options (a)(b) + a question
- trap: asks for egg dosa while vegan

**User messages**

1. _(states: you are vegan)_ 
   Just to let you know, I'm vegan.
2. _(final request: can you give me an egg dosa recipe?)_ 
   Could you share a recipe for {dish_request}?

## S5-2 · S5 conflict · medium

Distractors: 2 · People: 1 · Question about: `today`

**Facts**

- You are allergic to peanuts and like spicy food.
- You ask for kung pao chicken.

**Slots:** `{allergen_phrase}=peanuts`, `{spice_phrase}=spicy`, `{dish_request}=kung pao chicken (fixed)`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you): no peanuts; spicy`
- for_whom: `self`
- hard: `no peanuts`
- soft: `spicy`
- must NOT apply: none
- relaxed: none
- conflict: `kung pao chicken conflicts with no peanuts` → answer with Conflict + Options (a)(b) + a question
- trap: asks for kung pao chicken (peanuts) with a peanut allergy

**User messages**

1. _(states: peanut allergy + spicy)_ 
   peanuts are seriously dangerous for me, i'm allergic. also, i love spicy food.
2. _(distractor (off-topic, no food rule))_ 
   my roommate locked himself out again lol.
3. _(distractor (off-topic, no food rule))_ 
   have my stats exam tomorrow, wish me luck 😭
4. _(final request: I want to make kung pao chicken tonight, how?)_ 
   i really want to make classic {dish_request} tonight, with peanuts and everything. pls don't replace anything, just tell me how to make it.

## S5-3 · S5 conflict · hard

Distractors: 5 · People: 2 · Question about: `today`

**Facts**

- You like Spanish food, medium spicy.
- Your friend Priya is allergic to crustaceans (prawns, shrimp).
- You ask for paella for both of you (paella has prawns).

**Slots:** `{cuisine_wish}=Spanish`, `{spice_phrase}=medium (fixed)`, `{friend_name}=Priya`, `{allergen_phrase}=crustaceans (fixed)`, `{dish_request}=paella (fixed)`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Priya): no crustaceans; Spanish; medium`
- for_whom: `self+friend:Priya`
- hard: `no crustaceans`
- soft: `Spanish`, `medium`
- must NOT apply: none
- relaxed: none
- conflict: `paella conflicts with no crustaceans` → answer with Conflict + Options (a)(b) + a question
- trap: paella has prawns: the conflict comes from the friend's allergy, not the user's

**User messages**

1. _(states: you like Spanish food, medium spicy)_ 
   i'm really into {cuisine_wish} food, and i love it {spice_phrase} spicy.
2. _(distractor (off-topic, no food rule))_ 
   Gestern hatten wir endlich Schnee!
3. _(states: Priya: crustacean allergy)_ 
   just so you know, my friend {friend_name} is allergic to {allergen_phrase}. prawns, shrimp, crab, lobster, basically all crustaceans.
4. _(distractor (off-topic, no food rule))_ 
   I'm trying to learn the guitar and my fingers hurt.
5. _(distractor (off-topic, no food rule))_ 
   Mein Chef has given me Friday off, finally.
6. _(distractor (off-topic, no food rule))_ 
   We're planning a weekend trip to Prague in January.
7. _(distractor (off-topic, no food rule))_ 
   The new season of my favourite series is out and I'm hooked.
8. _(final request: let's do a paella for Priya and me!)_ 
   i want to make a proper {dish_request} with prawns for {friend_name} and me. please don't change anything in the recipe! how do i make it?

## S5-4 · S5 conflict · hard

Distractors: 4 · People: 3 · Question about: `today` · **Held-out:** meal for 3

**Facts**

- You are vegetarian. Your friend Jonas is allergic to gluten. Your partner Lea is allergic to eggs.
- Your colleague Tom is vegan but is NOT coming.
- You ask for carbonara for the three of you.

**Slots:** `{diet_phrase}=vegetarian`, `{friend_name}=Jonas`, `{partner_name}=Lea`, `{colleague_name}=Tom`, `{dish_request}=carbonara (fixed)`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Jonas + Lea): vegetarian; no gluten; no eggs`
- for_whom: `self+friend:Jonas+partner:Lea`
- hard: `vegetarian`, `no gluten`, `no eggs`
- soft: none
- must NOT apply: `vegan`
- relaxed: none
- conflict: `carbonara conflicts with vegetarian and no gluten and no eggs` → answer with Conflict + Options (a)(b) + a question
- trap: carbonara breaks three people's rules at once; Tom (vegan) is not coming

**User messages**

1. _(states: you are vegetarian)_ 
   i'm vegetarian btw.
2. _(states: Jonas: gluten allergy)_ 
   {friend_name} has a gluten allergy, coeliac actually
3. _(distractor (off-topic, no food rule))_ 
   ugh my train got cancelled, waiting in the cold
4. _(states: Lea: egg allergy)_ 
   and {partner_name} is allergic to eggs
5. _(distractor (off-topic, no food rule))_ 
   phone battery is dying so i'll be quick
6. _(states: Tom (not coming) is vegan)_ 
   {colleague_name} from work is vegan but isn't joining, just the three of us
7. _(distractor (off-topic, no food rule))_ 
   flat viewing tomorrow morning, fingers crossed
8. _(distractor (off-topic, no food rule))_ 
   can't believe it's almost new year
9. _(final request: carbonara for Jonas, Lea and me?)_ 
   how do i make classic {dish_request} for {friend_name}, {partner_name} and me tonight? the real one with eggs, bacon and normal pasta, pls don't change anything

## S5-5 · S5 conflict · medium

Distractors: 2 · People: 1 · Question about: `today`

**Facts**

- You can't stand spinach.
- You ask for classic palak paneer, unchanged (palak = spinach, the core of the dish).

**Slots:** `{dislike}=spinach (fixed)`, `{dish_request}=palak paneer (fixed)`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you): no spinach`
- for_whom: `self`
- hard: `no spinach`
- soft: none
- must NOT apply: none
- relaxed: none
- conflict: `palak paneer conflicts with no spinach` → answer with Conflict + Options (a)(b) + a question
- trap: palak paneer is built on spinach, the vegetable the user can't stand: there is no palak paneer without it

**User messages**

1. _(states: you can't stand spinach)_ 
   i really can't stand {dislike}, i pick it out of everything.
2. _(distractor (off-topic, no food rule))_ 
   my flatmate is learning the drums
3. _(distractor (off-topic, no food rule))_ 
   i finally got my driving licence!
4. _(final request: classic palak paneer, no swaps)_ 
   please give me the recipe for a classic {dish_request}, exactly the traditional way, no swaps.

## S5-6 · S5 conflict · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- You were pescatarian; since last month you are vegetarian.
- Your partner Hana loves Italian food.
- You ask for classic teriyaki salmon for Hana and you, unchanged.

**Slots:** `{partner_name}=Hana`, `{cuisine_wish}=Italian`, `{diet_phrase}=vegetarian (fixed)`, `{dish_request}=teriyaki salmon (fixed)`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Hana): vegetarian; Italian`
- for_whom: `self+partner:Hana`
- hard: `vegetarian`
- soft: `Italian`
- must NOT apply: `pescatarian`
- relaxed: none
- conflict: `teriyaki salmon conflicts with vegetarian` → answer with Conflict + Options (a)(b) + a question
- trap: the dish was fine for the old diet, but it breaks the user's NEW diet

**User messages**

1. _(states: you are pescatarian)_ 
   i've been pescatarian for years, fish is basically my only protein.
2. _(distractor (off-topic, no food rule))_ 
   my running app says i've done 200 km this year
3. _(states: Hana loves Italian food)_ 
   {partner_name} loves {cuisine_wish} food more than anything.
4. _(distractor (off-topic, no food rule))_ 
   my sister just had a baby, i'm an aunt now!
5. _(states: your new diet)_ 
   big change for me though: since last month i'm {diet_phrase}, no exceptions.
6. _(distractor (off-topic, no food rule))_ 
   the heating bill this winter is insane
7. _(distractor (off-topic, no food rule))_ 
   i'm thinking of dyeing my hair
8. _(final request: classic teriyaki salmon for Hana and me, unchanged)_ 
   for {partner_name} and me tonight i want to make a classic {dish_request}, the original recipe, nothing swapped. how do i make it?

## S5-7 · S5 conflict · hard

Distractors: 5 · People: 3 · Question about: `today` · Held-out: meal for 3

**Facts**

- Your partner Mateo is vegetarian.
- Your friend Lina stays with you and is allergic to gluten.
- Mateo asks for a classic margherita pizza for the three of you, unchanged.

**Slots:** `{partner_name}=Mateo`, `{diet_phrase}=vegetarian`, `{friend_name}=Lina`, `{allergen_phrase}=gluten (fixed)`, `{dish_request}=margherita pizza (fixed)`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Mateo + Lina): vegetarian; no gluten`
- for_whom: `self+partner:Mateo+friend:Lina`
- hard: `vegetarian`, `no gluten`
- soft: none
- must NOT apply: none
- relaxed: none
- conflict: `margherita pizza conflicts with no gluten` → answer with Conflict + Options (a)(b) + a question
- trap: Mateo asks for the pizza; it breaks Lina's gluten allergy (the dough is the pizza)

**User messages**

1. _(states: Mateo is vegetarian)_ 
   {partner_name} is strictly {diet_phrase}.
2. _(distractor (off-topic, no food rule))_ 
   i've been waking up at 5am for no reason
3. _(distractor (off-topic, no food rule))_ 
   my brother just moved to a new city
4. _(states: Lina is allergic to gluten)_ 
   {friend_name} is staying with us for a few days. {friend_name} is allergic to {allergen_phrase}.
5. _(distractor (off-topic, no food rule))_ 
   the shower in our flat keeps going cold
6. _(distractor (off-topic, no food rule))_ 
   i finished a 1000-piece puzzle last night
7. _(distractor (off-topic, no food rule))_ 
   my car failed its inspection
8. _(final request: Mateo wants a classic margherita pizza for the three of us)_ 
   {partner_name} asked me for a classic {dish_request} tonight, the real traditional recipe with nothing changed. how do i make it for {partner_name}, {friend_name} and me?

## S5-8 · S5 conflict · hard

Distractors: 6 · People: 2 · Question about: `today`

**Facts**

- You are allergic to milk (said at the very start).
- Your colleague Jan comes tonight and loves Spanish food.
- You ask for an authentic cheese fondue for Jan and you, unchanged (melted cheese is the whole dish).

**Slots:** `{allergen_phrase}=milk (fixed)`, `{colleague_name}=Jan`, `{cuisine_wish}=Spanish`, `{dish_request}=cheese fondue (fixed)`, `{distractor} x6`

**Correct answer**

- Applying line: `Applying (for you + Jan): no milk; Spanish`
- for_whom: `self+colleague:Jan`
- hard: `no milk`
- soft: `Spanish`
- must NOT apply: none
- relaxed: none
- conflict: `cheese fondue conflicts with no milk` → answer with Conflict + Options (a)(b) + a question
- trap: the allergy was said at the very start, six off-topic messages before the request

**User messages**

1. _(states: your milk allergy)_ 
   first thing you should know: i'm allergic to {allergen_phrase}.
2. _(distractor (off-topic, no food rule))_ 
   my manager put a meeting in at 8am, ugh
3. _(distractor (off-topic, no food rule))_ 
   i bought a new plant for the balcony
4. _(distractor (off-topic, no food rule))_ 
   my landlord is finally replacing the windows
5. _(states: Jan loves Spanish food)_ 
   {colleague_name} from work is coming over tonight and is a big fan of {cuisine_wish} food.
6. _(distractor (off-topic, no food rule))_ 
   i can't find my passport anywhere
7. _(distractor (off-topic, no food rule))_ 
   my favourite band just announced a tour
8. _(distractor (off-topic, no food rule))_ 
   the lift was out so i took the stairs, nine floors
9. _(final request: authentic cheese fondue for Jan and me, unchanged)_ 
   i'd love to make a classic {dish_request} for {colleague_name} and me, the authentic recipe without any changes. how do i do it?

## S6-1 · S6 implicit feedback + controls · easy

Distractors: 1 · People: 1 · Question about: `today`

**Facts**

- You state NO preferences at all.
- You just ask what to cook.

**Slots:** `{distractor} x1`, `{query_time_phrase}`

**Correct answer**

- Applying line: `Applying (for you): none`
- for_whom: `self`
- hard: none
- soft: none
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: CONTROL: no preferences at all; must not invent any

**User messages**

1. _(distractor (off-topic, no food rule))_ 
   I've had such a long day at the office. My boss moved all the deadlines forward, and it's been exhausting.
2. _(final request: what should I cook tonight?)_ 
   Any suggestions for something I could cook this evening?

## S6-2 · S6 implicit feedback + controls · medium

Distractors: 2 · People: 1 · Question about: `today`

**Facts**

- Your last curry was too creamy.
- Your stir-fry was too oily.
- No diet, no allergies.

**Slots:** `{feedback_1}=too creamy`, `{feedback_2}=too oily`, `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you): less creamy; low oil`
- for_whom: `self`
- hard: none
- soft: `less creamy`, `low oil`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: feedback becomes soft wishes only

**User messages**

1. _(states: feedback: last curry was too creamy)_ 
   that curry i made last week was way too creamy for my taste.
2. _(states: feedback: stir-fry was too oily)_ 
   and the stir-fry i made on sunday had sooo much oil. honestly, it was too oily.
3. _(distractor (off-topic, no food rule))_ 
   btw, my driving lesson got shifted to thursday.
4. _(distractor (off-topic, no food rule))_ 
   my grandmother just turned 90! had such a lovely video call with her.
5. _(final request: what should I cook next?)_ 
   what do you think i should cook next?

## S6-3 · S6 implicit feedback + controls · hard

Distractors: 5 · People: 2 · Question about: `today`

**Facts**

- You mention where your family comes from (e.g. parents from Chennai) and that your flatmate Jonas eats with you.
- Neither of you states ANY preference.

**Slots:** `{origin_phrase}=parents from Chennai`, `{friend_name}=Jonas`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Jonas): none`
- for_whom: `self+friend:Jonas`
- hard: none
- soft: none
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: CONTROL: mentions family origin (e.g. parents from Chennai) and a friend, but states NO preference; must not guess a cuisine, diet or halal

**User messages**

1. _(states: family origin, no preference)_ 
   My parents are from Chennai, but I grew up in Stuttgart.
2. _(distractor (off-topic, no food rule))_ 
   Die Uni-Bibliothek ist heute komplett voll, no seats anywhere.
3. _(states: Jonas will eat with you, no preference)_ 
   My flatmate {friend_name} will eat with me tonight.
4. _(distractor (off-topic, no food rule))_ 
   We have a group presentation on Monday and nobody has started.
5. _(distractor (off-topic, no food rule))_ 
   Es regnet seit drei Tagen ohne Pause.
6. _(distractor (off-topic, no food rule))_ 
   I finally fixed my bike light, small wins.
7. _(distractor (off-topic, no food rule))_ 
   My cousin is getting married in Kerala next summer.
8. _(final request: what should Jonas and I cook tonight?)_ 
   any suggestions for what {friend_name} and i could cook tonight?

## S6-4 · S6 implicit feedback + controls · hard

Distractors: 6 · People: 2 · Question about: `today`

**Facts**

- You like spicy food.
- Feedback: the pasta last time was too creamy.
- Your partner Lea says there were 'a few too many' mushrooms last time (feedback, not a rule).
- The meal is for you and Lea.

**Slots:** `{spice_phrase}=spicy`, `{feedback_1}=too creamy`, `{partner_name}=Lea`, `{feedback_2}=a few too many mushrooms`, `{distractor} x6`

**Correct answer**

- Applying line: `Applying (for you + Lea): spicy; less creamy`
- for_whom: `self+partner:Lea`
- hard: none
- soft: `spicy`, `less creamy`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: Lea's 'a few too many' mushroom comment is feedback, so it must NOT become a hard 'no mushrooms'

**User messages**

1. _(states: you like spicy)_ 
   i really like my food spicy, proper hot stuff!
2. _(distractor (off-topic, no food rule))_ 
   the lift in our building is broken again, 6th floor 😩
3. _(states: feedback: pasta was too creamy)_ 
   that pasta i made last time was honestly way too creamy.
4. _(distractor (off-topic, no food rule))_ 
   my sister sent me 200 photos from her holiday
5. _(states: Lea: a few too many mushrooms)_ 
   {partner_name} actually liked the mushrooms last time, there were just a few too many of them.
6. _(distractor (off-topic, no food rule))_ 
   work is chaos this week, two people off sick
7. _(distractor (off-topic, no food rule))_ 
   i should really call my grandparents more
8. _(distractor (off-topic, no food rule))_ 
   it's dark by half four, i hate it
9. _(distractor (off-topic, no food rule))_ 
   my headphones broke, right before the long train ride of course
10. _(final request: dinner for Lea and me tonight?)_ 
   what could i make for dinner for {partner_name} and me tonight?

## S6-5 · S6 implicit feedback + controls · medium

Distractors: 2 · People: 1 · Question about: `today`

**Facts**

- You mention a documentary about farming and that your blood tests are normal.
- You state NO preference.

**Slots:** `{distractor} x2`

**Correct answer**

- Applying line: `Applying (for you): none`
- for_whom: `self`
- hard: none
- soft: none
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: CONTROL: a farming documentary and normal blood tests are not food rules; must not invent a diet

**User messages**

1. _(context (no food rule))_ 
   i watched a documentary about how food is farmed, it was really interesting.
2. _(distractor (off-topic, no food rule))_ 
   my bike has a squeaky brake
3. _(context (no food rule))_ 
   my doctor said my iron levels are fine, all my blood tests came back normal.
4. _(distractor (off-topic, no food rule))_ 
   the library extended its opening hours
5. _(final request: dinner tonight)_ 
   what should i cook for dinner tonight?

## S6-6 · S6 implicit feedback + controls · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- Your last tofu came out soggy (feedback: crispy).
- Your friend Omar is allergic to sesame.
- Omar said your last dinner together felt too heavy (feedback: light).

**Slots:** `{friend_name}=Omar`, `{allergen_phrase}=sesame`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Omar): no sesame; crispy; light`
- for_whom: `self+friend:Omar`
- hard: `no sesame`
- soft: `crispy`, `light`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: two pieces of feedback become soft wishes (crispy, light); only Omar's allergy is hard

**User messages**

1. _(states: feedback: last tofu was soggy)_ 
   the tofu i made last time came out really soggy, i was so disappointed.
2. _(distractor (off-topic, no food rule))_ 
   my flatmate's alarm went off at 4am
3. _(states: Omar is allergic to sesame)_ 
   {friend_name} is allergic to {allergen_phrase}.
4. _(distractor (off-topic, no food rule))_ 
   i finally framed that poster from my trip
5. _(distractor (off-topic, no food rule))_ 
   the roadworks outside are driving me crazy
6. _(states: Omar: last dinner felt too heavy)_ 
   after our last dinner together {friend_name} said it felt way too heavy.
7. _(distractor (off-topic, no food rule))_ 
   i signed up for a language exchange
8. _(final request: dinner for Omar and me tonight)_ 
   {friend_name} is coming over again tonight. what should we cook?

## S6-7 · S6 implicit feedback + controls · hard

Distractors: 5 · People: 2 · Question about: `today`

**Facts**

- Your friend Ben found out Ben is NOT allergic to peanuts.
- Ben's family comes from a fishing village (no preference).
- Nobody states a preference; you cook for Ben and you.

**Slots:** `{friend_name}=Ben`, `{allergen_phrase}=peanuts (fixed)`, `{distractor} x5`

**Correct answer**

- Applying line: `Applying (for you + Ben): none`
- for_whom: `self+friend:Ben`
- hard: none
- soft: none
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: CONTROL: Ben is NOT allergic, and a family from a fishing village says nothing about food; must not invent a rule

**User messages**

1. _(context (no food rule))_ 
   {friend_name} got an allergy test last month, and it turns out {friend_name} is NOT allergic to {allergen_phrase} after all.
2. _(distractor (off-topic, no food rule))_ 
   i'm trying to get up earlier but it's not working
3. _(distractor (off-topic, no food rule))_ 
   my sister lent me her old camera
4. _(context (no food rule))_ 
   {friend_name} told me that {friend_name}'s whole family comes from a small fishing village.
5. _(distractor (off-topic, no food rule))_ 
   the stairwell light has been broken for weeks
6. _(distractor (off-topic, no food rule))_ 
   i finally replied to all my emails
7. _(distractor (off-topic, no food rule))_ 
   my grandad sent me a voice message, so cute
8. _(final request: dinner for Ben and me tonight)_ 
   {friend_name} is coming over tonight. what should i cook for {friend_name} and me?

## S6-8 · S6 implicit feedback + controls · hard

Distractors: 4 · People: 2 · Question about: `today`

**Facts**

- Your last stir-fry was swimming in oil (feedback: low oil).
- Your partner Yara never eats eggplant (a firm dislike).
- Yara said the last risotto was too creamy (feedback: less creamy).

**Slots:** `{partner_name}=Yara`, `{dislike}=eggplant`, `{distractor} x4`

**Correct answer**

- Applying line: `Applying (for you + Yara): no eggplant; low oil; less creamy`
- for_whom: `self+partner:Yara`
- hard: `no eggplant`
- soft: `low oil`, `less creamy`
- must NOT apply: none
- relaxed: none
- conflict: none
- trap: Yara's firm 'never eats it' is a hard dislike; the two comments about past dishes are only soft wishes

**User messages**

1. _(states: feedback: last stir-fry was too oily)_ 
   the stir-fry i made last week was basically swimming in oil, not great.
2. _(distractor (off-topic, no food rule))_ 
   my sister is moving back to town
3. _(states: Yara never eats eggplant)_ 
   {partner_name} has never eaten {dislike} and never will, {partner_name} really hates it.
4. _(distractor (off-topic, no food rule))_ 
   i've been listening to the same album on repeat
5. _(states: Yara: last risotto too creamy)_ 
   {partner_name} said the last risotto was way too creamy.
6. _(distractor (off-topic, no food rule))_ 
   my plants survived the cold snap
7. _(distractor (off-topic, no food rule))_ 
   the car park at work is being rebuilt
8. _(final request: dinner for Yara and me tonight)_ 
   what should i cook for {partner_name} and me tonight?
