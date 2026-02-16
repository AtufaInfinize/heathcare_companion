"""Seed the database with 5 chat + 5 voice demo conversations for client pitch."""

import json
import sqlite3
import uuid
from datetime import datetime, timedelta

DB_PATH = "wellbeing.db"

# ── Demo session IDs (fixed so they're predictable for the UI) ────────────

CHAT_SESSIONS = [
    {"id": "demo-chat-01", "label": "Workplace stress & sleep"},
    {"id": "demo-chat-02", "label": "Post-breakup loneliness"},
    {"id": "demo-chat-03", "label": "New parent exhaustion"},
    {"id": "demo-chat-04", "label": "Exam anxiety student"},
    {"id": "demo-chat-05", "label": "Retirement transition"},
]

VOICE_SESSIONS = [
    {"id": "demo-voice-01", "label": "Morning anxiety check-in"},
    {"id": "demo-voice-02", "label": "Burnout recovery"},
    {"id": "demo-voice-03", "label": "Grief and loss"},
    {"id": "demo-voice-04", "label": "Social anxiety"},
    {"id": "demo-voice-05", "label": "Chronic pain & mood"},
]

# ── Conversation data ─────────────────────────────────────────────────────

BASE_TIME = datetime(2026, 2, 15, 9, 0, 0)


def ts(minutes_offset):
    return (BASE_TIME + timedelta(minutes=minutes_offset)).strftime("%Y-%m-%d %H:%M:%S")


CHAT_CONVERSATIONS = [
    # ── Chat 1: Workplace stress & sleep ──────────────────────────────
    {
        "session": CHAT_SESSIONS[0],
        "start_offset": 0,
        "turns": [
            {
                "user": "I've been really stressed about work lately. My manager keeps piling on deadlines and I can't sleep at night because I'm worrying about everything.",
                "user_meta": {"mood": "stressed", "focus_areas": ["mindfulness", "sleep"], "available_minutes": 30},
                "assistant": "I hear you \u2014 carrying that kind of pressure while not sleeping well sounds genuinely draining. It makes complete sense that your mind is racing at night when the daytime demands feel relentless. You're not alone in feeling this way, and the fact that you're reaching out shows real self-awareness. Let's find a couple of small things that might help ease both the daytime tension and the nighttime worry.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "5-Minute Box Breathing", "description": "Inhale 4 counts, hold 4, exhale 4, hold 4. Repeat for 5 minutes during a work break.", "duration_minutes": 5, "reasoning": "Directly targets your stress response by activating the parasympathetic nervous system \u2014 a quick reset you can do right at your desk.", "category": "mindfulness"},
                            {"title": "Worry Dump Notepad", "description": "Before bed, write down every worry for 5 minutes, then close the notebook and set it aside.", "duration_minutes": 5, "reasoning": "Addresses your sleep difficulty by externalising racing thoughts so your mind can let go before sleep.", "category": "sleep"}
                        ],
                        "overall_reasoning": "This plan pairs an immediate daytime calming technique with a pre-sleep ritual to break the worry-insomnia cycle. Total: 10 minutes, well within your 30-minute window."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "anxious", "intensity": 0.72, "themes": ["work stress", "sleep difficulty", "deadline pressure"], "summary": "User is experiencing moderate-to-high anxiety driven by workplace demands and resulting insomnia."},
            },
            {
                "user": "The box breathing sounds doable. I've tried meditation apps before but I always quit after a few days. How do I make it stick this time?",
                "user_meta": {"mood": "stressed", "focus_areas": ["mindfulness"], "available_minutes": 30},
                "assistant": "That's a really honest observation, and it's actually super common \u2014 most people don't stick with meditation apps because they feel like one more obligation. Here's what makes box breathing different: it's only 5 minutes, you can do it eyes-open at your desk, and it works immediately because it directly activates your vagus nerve. The trick to making it stick is anchoring it to something you already do. Try doing it right after you pour your morning coffee, or right before your first meeting. After about a week, the anchor does the reminding for you.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "curious", "intensity": 0.45, "themes": ["habit formation", "self-doubt", "motivation"], "summary": "User is open to trying but has self-doubt from past failed attempts. Seeking practical adherence advice."},
            },
            {
                "user": "That anchor idea is clever. I'll try it with my morning coffee. Also, I had a really rough meeting today where my manager criticised my work in front of the whole team. I feel humiliated.",
                "user_meta": {"mood": "sad", "focus_areas": ["mindfulness", "social"], "available_minutes": 20},
                "assistant": "Oh, that sounds incredibly painful. Being criticised publicly like that \u2014 it hits differently than private feedback. That sense of humiliation is completely valid; it's not about being too sensitive, it's about basic respect. It takes courage to share this. Right now, the most important thing is to let yourself feel what you're feeling without judging it. Later, when you're ready, we can think about how to address it. But right now, you don't need to fix anything \u2014 you need to be heard. I'm here.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Self-Compassion Pause", "description": "Place your hand on your chest, take three slow breaths, and silently say: 'This is hard. I'm doing my best.'", "duration_minutes": 3, "reasoning": "Addresses the acute humiliation by grounding you in self-compassion rather than self-criticism.", "category": "mindfulness"},
                            {"title": "Reach Out to a Trusted Friend", "description": "Text or call one person you trust and share what happened \u2014 even briefly.", "duration_minutes": 10, "reasoning": "Social connection after public embarrassment counteracts the isolation that shame creates.", "category": "social"}
                        ],
                        "overall_reasoning": "When we're humiliated, our instinct is to withdraw. This plan gently counteracts that with self-compassion first, then human connection."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "humiliated", "intensity": 0.85, "themes": ["public criticism", "workplace conflict", "shame", "vulnerability"], "summary": "User experienced acute humiliation from public criticism by manager. High emotional intensity requiring empathetic validation."},
            },
            {
                "user": "Thank you. I actually feel a little better just talking about it. I'll try the self-compassion pause tonight.",
                "user_meta": {"mood": "okay", "focus_areas": [], "available_minutes": 30},
                "assistant": "I'm really glad you feel even a little lighter. That takes real openness, and you should give yourself credit for that. The self-compassion pause is simple but surprisingly powerful \u2014 let me know how it goes. And remember, one tough meeting doesn't define your work or your worth. I'm here whenever you want to talk.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "relieved", "intensity": 0.40, "themes": ["gratitude", "emotional processing", "openness"], "summary": "User shows emotional relief from being heard. Shift from high distress to cautious optimism."},
            },
        ],
    },

    # ── Chat 2: Post-breakup loneliness ───────────────────────────────
    {
        "session": CHAT_SESSIONS[1],
        "start_offset": 60,
        "turns": [
            {
                "user": "My partner and I broke up last week after 3 years. I keep waking up reaching for them and then remembering. The apartment feels so empty.",
                "user_meta": {"mood": "sad", "focus_areas": ["social", "mindfulness"], "available_minutes": 45},
                "assistant": "Three years is a long time, and what you're describing \u2014 that automatic reaching and then the wave of remembering \u2014 is one of the most painful parts of loss. Your body hasn't caught up with what your mind already knows. That emptiness in the apartment is real and it's heavy. Please don't rush yourself through this. Grief after a breakup deserves the same gentleness as any other kind of loss.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Gentle Morning Grounding", "description": "When you wake, before getting up, name 5 things you can see, 4 you can touch, 3 you can hear. This anchors you in the present moment.", "duration_minutes": 5, "reasoning": "Targets the specific trigger of waking up and reaching for your partner \u2014 redirects the mind before the grief spiral begins.", "category": "mindfulness"},
                            {"title": "Reconnect with One Friend", "description": "Reach out to a friend you haven't talked to in a while. Even a 15-minute call.", "duration_minutes": 20, "reasoning": "After a breakup, your social world shrinks because many activities were shared. Rebuilding non-partner connections counteracts isolation.", "category": "social"}
                        ],
                        "overall_reasoning": "This plan addresses the two hardest moments: waking up alone and spending evenings in an empty apartment. Small anchors for the morning, social reconnection for the rest."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "grief", "intensity": 0.88, "themes": ["breakup", "loneliness", "loss", "empty home"], "summary": "User is in acute grief after a 3-year relationship ending. High emotional intensity with physical and environmental triggers."},
            },
            {
                "user": "I tried calling my friend but ended up crying the whole time. I feel like I'm being too much.",
                "user_meta": {"mood": "sad", "focus_areas": ["social"], "available_minutes": 30},
                "assistant": "You are not being too much. Full stop. Crying with a friend after a breakup is not a burden \u2014 it's trust. And the fact that your friend stayed on the call tells you they can hold space for you. We're taught that grief should be quiet and private, but it really shouldn't. Your tears are not weakness; they're your heart processing something enormous. Let yourself be held by the people who care about you. That's what they're there for.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "shame", "intensity": 0.65, "themes": ["vulnerability", "self-judgment", "fear of being a burden"], "summary": "User feels shame about emotional expression. Secondary to grief \u2014 internalised belief that showing pain is 'too much'."},
            },
            {
                "user": "You're right. She actually said she was glad I called. Maybe I should plan something with her this weekend instead of sitting alone.",
                "user_meta": {"mood": "okay", "focus_areas": ["social", "relaxation"], "available_minutes": 60},
                "assistant": "That's a beautiful instinct \u2014 listen to it. You don't need to plan anything elaborate; even a walk and a coffee would be meaningful. The goal isn't to distract yourself from the grief but to remind your nervous system that you're not alone in the world. Your friend reaching back is proof of that.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Weekend Coffee Walk", "description": "Plan a low-key outing with your friend \u2014 grab coffee and walk somewhere with nature.", "duration_minutes": 60, "reasoning": "Combines social connection with gentle movement and nature exposure, all of which are evidence-based mood boosters.", "category": "social"},
                            {"title": "Evening Wind-Down Stretch", "description": "Before bed, do a 10-minute gentle stretching routine with calming music.", "duration_minutes": 10, "reasoning": "Helps release the physical tension that grief stores in the body, and creates a peaceful pre-sleep ritual for those hard evenings alone.", "category": "relaxation"}
                        ],
                        "overall_reasoning": "Social connection for the daytime loneliness, body-based relaxation for the evening emptiness. Both address the physical dimension of grief."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "hopeful", "intensity": 0.50, "themes": ["social reconnection", "initiative", "self-care"], "summary": "Positive shift \u2014 user is moving from isolation to proactive social engagement. Grief still present but agency is emerging."},
            },
        ],
    },

    # ── Chat 3: New parent exhaustion ─────────────────────────────────
    {
        "session": CHAT_SESSIONS[2],
        "start_offset": 180,
        "turns": [
            {
                "user": "I had a baby 6 weeks ago and I'm so tired I can barely think straight. I love her but I feel like I'm failing at everything \u2014 motherhood, my relationship, even basic hygiene.",
                "user_meta": {"mood": "stressed", "focus_areas": ["sleep", "mindfulness"], "available_minutes": 15},
                "assistant": "First: you are not failing. You are six weeks into the most exhausting transformation a human body and mind can go through, running on broken sleep, while keeping a tiny human alive. That is not failure \u2014 that is extraordinary. The fact that you notice these things and care about them tells me you're a deeply thoughtful parent. Please hear me when I say: 'good enough' is not a consolation prize. It IS the goal right now.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "One-Minute Reset Breath", "description": "When overwhelmed, pause and take 4 slow belly breaths. Just 60 seconds.", "duration_minutes": 1, "reasoning": "Designed for exhausted parents \u2014 even 1 minute of intentional breathing lowers cortisol. You can do this while holding the baby.", "category": "mindfulness"},
                            {"title": "Power Nap When Baby Sleeps", "description": "Next time the baby naps, set a 20-minute timer and lie down. Don't clean, don't scroll \u2014 just rest.", "duration_minutes": 20, "reasoning": "Sleep deprivation is the root of most of what you're feeling. Even one 20-minute nap can restore cognitive function and emotional regulation.", "category": "sleep"}
                        ],
                        "overall_reasoning": "With only 15 minutes available, everything must be ultra-low effort. A 1-minute breathing reset plus prioritising sleep over chores addresses the core issue: your tank is empty."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "overwhelmed", "intensity": 0.82, "themes": ["new parent", "sleep deprivation", "self-criticism", "identity shift"], "summary": "New mother at 6 weeks postpartum experiencing intense overwhelm and self-critical thoughts. Sleep deprivation is amplifying negative self-perception."},
            },
            {
                "user": "I cried reading that. My husband keeps saying I should 'nap when the baby naps' but there's always laundry or dishes. I feel guilty resting.",
                "user_meta": {"mood": "sad", "focus_areas": ["sleep"], "available_minutes": 15},
                "assistant": "The laundry and dishes will still be there after your nap. But the version of you that's present, patient, and kind to yourself? She needs sleep to show up. Guilt about resting is one of the cruelest things our culture does to new mothers. Resting IS productive. It's the most important thing you can do for your baby, because a rested parent is a safer, more attuned parent. If it helps: give yourself permission by reframing it. You're not 'napping instead of doing laundry.' You're 'restoring your capacity to care for your daughter.' That's not laziness. That's love.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "guilt", "intensity": 0.70, "themes": ["rest guilt", "domestic pressure", "partner dynamics", "cultural expectations"], "summary": "User intellectually understands the need for rest but is blocked by guilt and internalised expectations about motherhood."},
            },
            {
                "user": "I just showed my husband what you said about resting being love. He teared up and said he'd take the baby so I can sleep. I think we needed to hear that together.",
                "user_meta": {"mood": "good", "focus_areas": [], "available_minutes": 15},
                "assistant": "That makes my heart so full. The fact that you shared it with him \u2014 and that he responded with that kind of tenderness \u2014 tells me you two are a real team, even when it doesn't feel like it. Go take that nap. You've more than earned it. And when you wake up, the world will look a little different. I promise.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "grateful", "intensity": 0.60, "themes": ["partner connection", "breakthrough", "emotional support"], "summary": "Significant positive shift. User shared the conversation with partner, creating a moment of mutual understanding. Emotional tone moved from guilt to gratitude."},
            },
        ],
    },

    # ── Chat 4: Exam anxiety student ──────────────────────────────────
    {
        "session": CHAT_SESSIONS[3],
        "start_offset": 300,
        "turns": [
            {
                "user": "I have my final exams in 2 weeks and I'm panicking. I've been studying 12 hours a day but nothing seems to stick. I keep thinking I'm going to fail.",
                "user_meta": {"mood": "anxious", "focus_areas": ["productivity", "mindfulness"], "available_minutes": 20},
                "assistant": "Twelve hours a day \u2014 that's an enormous amount of effort, and I want you to recognise that first. The problem isn't that you're not working hard enough. It's likely that your brain is so flooded with stress hormones that it literally can't consolidate new memories. When anxiety is high, the hippocampus (your memory centre) goes offline. So the cruel irony is: the harder you push through panic, the less you retain. Let's break this cycle.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Pomodoro with Breathing Breaks", "description": "Study for 25 minutes, then do 5 minutes of slow breathing. Repeat. Cap at 6 hours total.", "duration_minutes": 30, "reasoning": "Reduces study time but increases retention. The breathing breaks give your hippocampus time to consolidate. Quality over quantity.", "category": "productivity"},
                            {"title": "Pre-Study 5-Minute Grounding", "description": "Before each study session, do a body scan: feet on floor, 5 deep breaths, set one specific goal for the session.", "duration_minutes": 5, "reasoning": "Lowers cortisol before studying, priming your brain for learning instead of panic.", "category": "mindfulness"}
                        ],
                        "overall_reasoning": "The core issue is stress-blocked learning, not lack of effort. Shorter, calmer study sessions will paradoxically help you retain more than 12-hour panic marathons."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "panicked", "intensity": 0.80, "themes": ["exam anxiety", "performance pressure", "memory problems", "overworking"], "summary": "Student in acute exam panic with counterproductive study patterns. High anxiety is likely impairing memory consolidation."},
            },
            {
                "user": "Wait, less studying could actually help me learn more? That feels so counterintuitive. But honestly, I've been rereading the same chapter for 3 days and still can't remember it.",
                "user_meta": {"mood": "anxious", "focus_areas": ["productivity"], "available_minutes": 20},
                "assistant": "Exactly \u2014 and the fact that you've been rereading the same chapter for 3 days is actually the proof. Your brain is telling you something: the current approach isn't working. It's not a character flaw; it's neuroscience. Think of your brain like a muscle. If you tried to do bicep curls for 12 hours straight, your arm wouldn't get stronger \u2014 it would give out. Your brain works the same way. The consolidation happens during the breaks, during sleep, during the moments when you're NOT actively cramming. Try the Pomodoro approach tomorrow and notice whether you feel different after just two cycles. I think you'll be surprised.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "curious", "intensity": 0.55, "themes": ["openness to change", "self-awareness", "study strategy"], "summary": "User is beginning to question their approach. Shift from panic to curiosity about new methods. Resistance is lowering."},
            },
            {
                "user": "I tried the Pomodoro thing today. Only studied 5 hours but I actually finished two chapters AND remembered them. I feel... hopeful?",
                "user_meta": {"mood": "good", "focus_areas": ["productivity"], "available_minutes": 20},
                "assistant": "YES. That 'hopeful' feeling? That's your brain saying thank you. Two chapters retained in 5 hours is worth infinitely more than 12 hours of panicked rereading. You just proved to yourself that you CAN learn effectively \u2014 you just needed to work WITH your brain instead of against it. Keep this rhythm going. And get some sleep tonight. Your brain does its best filing work while you're asleep.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Keep the Pomodoro Rhythm", "description": "Continue 25-on/5-off cycles. Maximum 6 hours of focused study per day.", "duration_minutes": 30, "reasoning": "Yesterday proved the method works for you. Consistency over the next 2 weeks will compound the results.", "category": "productivity"},
                            {"title": "Sleep Before Midnight", "description": "Be in bed by 11:30 PM. No screens for 30 minutes before. Let your brain consolidate.", "duration_minutes": 0, "reasoning": "Sleep is when short-term memories become long-term. This is your secret weapon for exams.", "category": "sleep"}
                        ],
                        "overall_reasoning": "You've found what works. Now the goal is consistency and protecting your sleep. Two weeks of this rhythm will have you walking into that exam feeling prepared, not panicked."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "hopeful", "intensity": 0.65, "themes": ["progress", "self-efficacy", "study success"], "summary": "Significant positive shift. User experimented with new approach and experienced tangible results. Anxiety has decreased markedly."},
            },
        ],
    },

    # ── Chat 5: Retirement transition ─────────────────────────────────
    {
        "session": CHAT_SESSIONS[4],
        "start_offset": 420,
        "turns": [
            {
                "user": "I retired 3 months ago after 35 years in engineering. Everyone says I should be happy but I feel completely lost. I don't know who I am without my job title.",
                "user_meta": {"mood": "low", "focus_areas": ["social", "productivity"], "available_minutes": 60},
                "assistant": "Thirty-five years. That's not just a career \u2014 that's an identity, a community, a daily rhythm. When that disappears, even voluntarily, it leaves a void that 'enjoy your retirement' doesn't begin to fill. What you're feeling isn't ingratitude. It's grief for a version of yourself. And it's one of the most underacknowledged transitions in adult life. You spent 35 years knowing exactly who you were on Monday morning. Now you have to figure that out again. That's genuinely hard, and it deserves to be taken seriously.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Weekly Mentoring Session", "description": "Reach out to a local university or coding bootcamp and offer 1 hour/week mentoring engineering students.", "duration_minutes": 60, "reasoning": "Your 35 years of expertise doesn't disappear because HR sent a farewell email. Mentoring lets you use your identity as an engineer while building new social connections.", "category": "social"},
                            {"title": "Daily Morning Walk with Intention", "description": "Walk for 30 minutes each morning, replacing the 'commute ritual' with a new one.", "duration_minutes": 30, "reasoning": "Retirement removes daily structure. A morning walk recreates a 'start of day' anchor and has strong evidence for mood regulation.", "category": "exercise"}
                        ],
                        "overall_reasoning": "The core loss is identity and structure. Mentoring preserves your professional identity in a new context, while the morning walk replaces the lost commute ritual."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "lost", "intensity": 0.75, "themes": ["identity loss", "retirement", "purposelessness", "social expectations"], "summary": "User experiencing existential disorientation after long career. The gap between expected happiness and actual emptiness is causing additional distress."},
            },
            {
                "user": "The mentoring idea actually excites me. I used to love training junior engineers. I just didn't think anyone would want advice from a retiree.",
                "user_meta": {"mood": "okay", "focus_areas": ["social"], "available_minutes": 60},
                "assistant": "Are you kidding? Engineering students would be LUCKY to learn from someone with 35 years of real-world experience. Textbooks teach theory; you teach judgment, problem-solving under pressure, and what actually matters on the job. That knowledge is rare and incredibly valuable. The imposter syndrome you're feeling? It's the same voice that made you great at your job \u2014 the one that says 'I should know more.' But in this case, you already do. You just need to share it.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "excited", "intensity": 0.55, "themes": ["renewed purpose", "imposter syndrome", "teaching", "self-doubt"], "summary": "Positive engagement with mentoring suggestion. Excitement mixed with self-doubt about relevance. Identity is beginning to reconstruct."},
            },
            {
                "user": "I just emailed the local university. They responded within an hour saying they'd love to have me. I start next Tuesday. For the first time in months, I'm looking forward to something.",
                "user_meta": {"mood": "great", "focus_areas": [], "available_minutes": 60},
                "assistant": "That gave me chills. From 'I don't know who I am' to 'I start next Tuesday' in one conversation. You did that. I just pointed you toward something that was already in you \u2014 the teacher, the mentor, the person who lights up when sharing knowledge. Next Tuesday isn't just a volunteer session. It's the beginning of your next chapter. And I have a feeling it's going to be one of the best ones yet.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "joyful", "intensity": 0.85, "themes": ["purpose found", "agency", "forward momentum", "new beginning"], "summary": "Remarkable transformation. User went from existential emptiness to concrete action and genuine anticipation. Identity reconstruction is underway."},
            },
        ],
    },
]


VOICE_CONVERSATIONS = [
    # ── Voice 1: Morning anxiety check-in ─────────────────────────────
    {
        "session": VOICE_SESSIONS[0],
        "start_offset": 30,
        "turns": [
            {
                "user": "Good morning. I woke up with this knot in my stomach and I can't figure out why. Everything feels sort of dreadful even though nothing specific happened.",
                "user_meta": None,
                "assistant": "Good morning. That free-floating anxiety \u2014 the kind where your body sounds the alarm but your mind can't find the threat \u2014 is really unsettling. It doesn't need a reason to be real. Sometimes our nervous system just wakes up in fight-or-flight mode, especially if we've been carrying stress for a while. Can you try something with me right now? Put your feet flat on the floor and take three slow breaths. Let's just settle your nervous system a little before we talk.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Morning Body Scan", "description": "Lie still for 5 minutes. Scan from head to toes, noticing tension without trying to fix it.", "duration_minutes": 5, "reasoning": "Addresses the disconnect between physical anxiety and mental confusion by building body awareness.", "category": "mindfulness"}
                        ],
                        "overall_reasoning": "Free-floating anxiety responds best to body-based interventions rather than cognitive analysis. Start with the body, the mind follows."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "anxious", "intensity": 0.68, "themes": ["free-floating anxiety", "morning dread", "somatic symptoms"], "summary": "User experiencing generalised morning anxiety without identifiable trigger. Physical symptoms (stomach knot) prominent."},
            },
            {
                "user": "Okay I did the three breaths. That actually helped a little. The knot is still there but it's smaller. I think maybe it's because I have a dentist appointment today and I hate the dentist.",
                "user_meta": None,
                "assistant": "There it is. Sometimes the body knows before the mind catches up. Dental anxiety is incredibly common and nothing to feel silly about. The knot makes sense now. Here's what might help: before the appointment, do your box breathing in the waiting room. And give yourself something nice to look forward to afterwards \u2014 a good coffee, a walk in the park. Something that says 'I did a hard thing and I'm rewarding myself for it.'",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Waiting Room Box Breathing", "description": "Before the appointment, do 2 minutes of box breathing (4-4-4-4) in the waiting room.", "duration_minutes": 2, "reasoning": "Pre-emptively lowers anxiety before the stressor. Works even better now that you've practiced it this morning.", "category": "mindfulness"},
                            {"title": "Post-Dentist Reward", "description": "Plan a specific treat for after the appointment \u2014 coffee, a podcast walk, or lunch at your favourite spot.", "duration_minutes": 30, "reasoning": "Creating a reward association with dentist visits gradually reduces the anticipatory dread over time.", "category": "relaxation"}
                        ],
                        "overall_reasoning": "Address the anxiety both before (breathing) and after (reward) the trigger event. This builds a positive association over time."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "relieved", "intensity": 0.45, "themes": ["dental anxiety", "self-awareness", "coping"], "summary": "User identified the anxiety trigger. Relief at understanding the cause. Anxiety present but more manageable."},
            },
        ],
    },

    # ── Voice 2: Burnout recovery ─────────────────────────────────────
    {
        "session": VOICE_SESSIONS[1],
        "start_offset": 90,
        "turns": [
            {
                "user": "I think I'm burned out. Like really burned out. I used to love my job in healthcare but now I dread every shift. I'm snapping at patients and I hate myself for it.",
                "user_meta": None,
                "assistant": "What you're describing sounds like textbook burnout, and the fact that you're snapping at patients \u2014 and then hating yourself for it \u2014 tells me you still deeply care. Burnout doesn't mean you've stopped caring. It means you've been caring so much, for so long, with so little refuelling, that your emotional tank is empty. The self-hatred is unfair to you. You're not becoming a bad person. You're becoming an exhausted one. And there's a huge difference.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Micro-Recovery Between Patients", "description": "Between each patient, take 30 seconds: close your eyes, drop your shoulders, take 2 breaths.", "duration_minutes": 1, "reasoning": "Healthcare burnout is cumulative \u2014 tiny recovery moments throughout the day prevent the emotional dam from breaking.", "category": "mindfulness"},
                            {"title": "After-Shift Decompression Walk", "description": "Before going home, walk for 15 minutes. Don't call anyone, don't listen to anything. Just walk.", "duration_minutes": 15, "reasoning": "Creates a psychological boundary between 'work self' and 'home self.' Many healthcare workers carry the shift home; this walk is the airlock.", "category": "exercise"}
                        ],
                        "overall_reasoning": "Burnout recovery in healthcare requires both in-shift micro-breaks and a post-shift ritual. You can't quit tomorrow, but you can start protecting yourself today."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "exhausted", "intensity": 0.85, "themes": ["healthcare burnout", "compassion fatigue", "self-criticism", "identity crisis"], "summary": "Healthcare worker experiencing severe burnout with compassion fatigue. Self-directed anger amplifying the cycle."},
            },
            {
                "user": "The walk idea is smart. I usually just get in my car and drive home replaying every interaction. By the time I get home I'm already angry.",
                "user_meta": None,
                "assistant": "That replay loop is your brain's way of trying to process, but without a dedicated space for it, it just becomes rumination. The walk replaces that. It's not about 'clearing your mind' \u2014 it's about giving the processing a container with a beginning and an end. Walk, let the thoughts come, and when you reach your car, you leave them on the pavement. It won't be perfect at first. But after a week, you'll notice you arrive home a little more like yourself.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "reflective", "intensity": 0.55, "themes": ["rumination patterns", "work-life boundary", "openness to change"], "summary": "User recognising unhealthy patterns. Engaged with practical suggestion. Burnout intensity unchanged but agency increasing."},
            },
            {
                "user": "I did the walk today after my shift. I almost didn't, but I forced myself. And you know what, I actually felt different when I got home. My wife noticed too.",
                "user_meta": None,
                "assistant": "That is incredible. And the most telling part? Your wife noticed. When the people around us can see the change, it's real. You 'almost didn't' but you did it anyway \u2014 that's what resilience looks like. Not feeling motivated. Just doing the thing even when you don't want to. I'm proud of you. Keep walking.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "encouraged", "intensity": 0.60, "themes": ["behavioral change", "family validation", "resilience"], "summary": "User took action despite resistance and experienced tangible results. Partner validation reinforcing the change."},
            },
        ],
    },

    # ── Voice 3: Grief and loss ───────────────────────────────────────
    {
        "session": VOICE_SESSIONS[2],
        "start_offset": 150,
        "turns": [
            {
                "user": "My dad passed away two months ago. Everyone says it gets easier but it doesn't. I keep picking up the phone to call him and then remembering.",
                "user_meta": None,
                "assistant": "I'm so sorry about your dad. And I want to gently push back on 'it gets easier.' It doesn't get easier \u2014 it gets different. The love doesn't shrink; you just slowly build a life around the shape of the loss. And that automatic reaching for the phone? That's not you forgetting. That's love encoded so deeply into your body that it moves before your conscious mind catches up. That's beautiful, even when it hurts.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Letter to Dad", "description": "Write a letter to your dad. Tell him what you'd say if he picked up the phone. You don't have to show anyone.", "duration_minutes": 20, "reasoning": "Continuing bonds theory shows that maintaining a symbolic relationship with the deceased aids grief processing. The letter gives those unsent calls somewhere to go.", "category": "mindfulness"}
                        ],
                        "overall_reasoning": "Grief doesn't need fixing \u2014 it needs expression. The letter provides a channel for the love that has nowhere to go."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "grief", "intensity": 0.90, "themes": ["parental loss", "bereavement", "continuing bonds", "platitudes fatigue"], "summary": "User in active grief two months after father's death. Frustrated with unhelpful platitudes. Physical habit of calling indicates deep attachment."},
            },
            {
                "user": "I wrote the letter. I told him about my promotion at work. He would have been so proud. I'm crying but it feels good, if that makes sense.",
                "user_meta": None,
                "assistant": "It makes perfect sense. Those tears aren't sad tears \u2014 they're love tears. And somewhere in you, you already know he'd be proud. You don't need him to say it to know it's true. The letter worked because grief isn't about letting go. It's about finding new ways to hold on. You just found yours.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "bittersweet", "intensity": 0.75, "themes": ["continuing bonds", "emotional release", "love expression", "pride"], "summary": "Cathartic grief expression through letter writing. User experiencing bittersweet emotion \u2014 simultaneously sad and relieved. Healthy grief processing."},
            },
        ],
    },

    # ── Voice 4: Social anxiety ───────────────────────────────────────
    {
        "session": VOICE_SESSIONS[3],
        "start_offset": 210,
        "turns": [
            {
                "user": "I have a work dinner party tonight and I'm dreading it. I always freeze up in group conversations and then spend the whole drive home cringing at everything I said.",
                "user_meta": None,
                "assistant": "Social anxiety has this cruel double-punch: the dread before AND the cringe replay after. But here's something that might help: most people at that dinner are thinking about how THEY come across, not analysing what you said. That post-event cringe? Research shows it's almost always disproportionate to reality. The things you're cringing about, other people didn't even notice. Let's make tonight a little more manageable.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "The Question Strategy", "description": "Prepare 3 open-ended questions ('How did you get into your field?' 'What's been the highlight of your week?'). In group settings, the person asking questions is seen as the most likeable.", "duration_minutes": 5, "reasoning": "Shifts the pressure from 'performing' to 'listening.' Questions make you appear interested and engaged while reducing the cognitive load of generating conversation.", "category": "social"},
                            {"title": "Pre-Party Grounding", "description": "10 minutes before arriving, sit in your car and do slow breathing. Set an intention: 'I only need one good conversation tonight.'", "duration_minutes": 10, "reasoning": "Lowers the bar from 'I need to be charming all night' to 'one genuine connection.' This makes the event feel achievable.", "category": "mindfulness"}
                        ],
                        "overall_reasoning": "Social anxiety thrives on high expectations. These strategies lower the bar (one good conversation), shift the burden (questions > performance), and regulate the body (breathing before arrival)."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "dread", "intensity": 0.72, "themes": ["social anxiety", "anticipatory anxiety", "post-event processing", "self-consciousness"], "summary": "User experiencing anticipatory social anxiety with characteristic pre-event dread and post-event rumination pattern."},
            },
            {
                "user": "I'm back from the dinner. I used the question strategy and people actually seemed to enjoy talking to me. One colleague said I was 'the easiest person to talk to.' I'm in shock.",
                "user_meta": None,
                "assistant": "Read that back to yourself: 'the easiest person to talk to.' That's not shock \u2014 that's evidence. Evidence that the story your anxiety tells you ('you're awkward, people are judging you') is just that: a story. Not the truth. You didn't become a different person tonight. You just stopped trying to perform and started being curious about others. That IS who you are. Your anxiety just never let you see it.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "surprised", "intensity": 0.70, "themes": ["positive social feedback", "schema violation", "self-concept shift"], "summary": "User received positive social feedback that contradicts their anxiety-based self-narrative. Genuine surprise indicates a potential belief shift."},
            },
        ],
    },

    # ── Voice 5: Chronic pain & mood ──────────────────────────────────
    {
        "session": VOICE_SESSIONS[4],
        "start_offset": 270,
        "turns": [
            {
                "user": "I have chronic back pain and it's been really bad this week. The pain makes me irritable and then I feel guilty for snapping at my kids. It's this awful cycle.",
                "user_meta": None,
                "assistant": "Living with chronic pain is exhausting in a way that people who don't experience it rarely understand. It's not just the physical sensation \u2014 it's the constant mental drain of managing it, of trying to be 'normal' when your body is screaming. And then the guilt when your patience runs out? That's the cruelest part of the cycle. You're not a bad parent. You're a parent in pain. And pain borrows from your patience budget before you even start the day.",
                "assistant_meta": {
                    "plan": {
                        "actions": [
                            {"title": "Gentle Evening Stretch Routine", "description": "10 minutes of slow, supported stretching before bed. Focus on lower back and hip flexors.", "duration_minutes": 10, "reasoning": "Gentle movement can modulate pain signals and improve sleep quality, which in turn helps emotional regulation the next day.", "category": "exercise"},
                            {"title": "Pain-Day Communication Script", "description": "Tell your kids: 'My back is hurting a lot today, so I might be grumpy. It's not because of you.' Age-appropriate honesty.", "duration_minutes": 2, "reasoning": "Children often internalise a parent's irritability. Naming the cause out loud protects them and reduces your guilt.", "category": "social"}
                        ],
                        "overall_reasoning": "Addresses both the physical pain (gentle stretching) and the relational guilt (honest communication). Breaking the silence about pain with your kids breaks the guilt cycle."
                    },
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "frustrated", "intensity": 0.78, "themes": ["chronic pain", "parental guilt", "irritability", "pain-mood cycle"], "summary": "User caught in chronic pain-irritability-guilt cycle. Pain is the root cause but parental guilt is the primary emotional burden."},
            },
            {
                "user": "I tried the communication script with my 8 year old. She hugged me and said 'I'm sorry your back hurts, daddy.' Then she brought me a pillow. I nearly lost it.",
                "user_meta": None,
                "assistant": "Kids are extraordinary when we let them in. Your daughter didn't need you to be perfect. She just needed to understand. And look what happened \u2014 she didn't pull away. She moved closer. She brought you a pillow. That's a child who feels safe enough to care for her dad. That's not a failure of parenting. That's the proof that you've been doing it right all along.",
                "assistant_meta": {
                    "plan": None,
                    "guardrails": {"approved": True, "issues": [], "suggested_fixes": []}
                },
                "sentiment": {"primary_emotion": "moved", "intensity": 0.82, "themes": ["parent-child connection", "vulnerability", "emotional breakthrough", "compassion received"], "summary": "Deeply moving interaction with child. User's vulnerability was met with compassion, breaking the guilt cycle. Significant emotional release."},
            },
        ],
    },
]


def seed_database():
    """Populate the database with demo conversations."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Ensure schema exists
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS sessions (
        session_id   TEXT PRIMARY KEY,
        created_at   TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS messages (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id   TEXT NOT NULL REFERENCES sessions(session_id),
        role         TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
        content      TEXT NOT NULL,
        metadata     TEXT,
        created_at   TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS checkpoints (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id   TEXT NOT NULL REFERENCES sessions(session_id),
        step_name    TEXT NOT NULL,
        state_json   TEXT NOT NULL,
        created_at   TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS step_logs (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id   TEXT NOT NULL REFERENCES sessions(session_id),
        step_name    TEXT NOT NULL,
        duration_ms  REAL,
        input_json   TEXT,
        output_json  TEXT,
        created_at   TEXT NOT NULL DEFAULT (datetime('now'))
    );
    """)

    all_conversations = CHAT_CONVERSATIONS + VOICE_CONVERSATIONS
    total_turns = 0

    for conv in all_conversations:
        sid = conv["session"]["id"]
        offset = conv["start_offset"]

        session_start = ts(offset)
        session_end = ts(offset + len(conv["turns"]) * 3 + 2)

        # Create session
        cur.execute(
            "INSERT OR REPLACE INTO sessions (session_id, created_at, updated_at) VALUES (?, ?, ?)",
            (sid, session_start, session_end),
        )

        for i, turn in enumerate(conv["turns"]):
            turn_offset = offset + i * 3
            user_ts = ts(turn_offset)
            assistant_ts = ts(turn_offset + 1)

            # Save user message
            cur.execute(
                "INSERT INTO messages (session_id, role, content, metadata, created_at) VALUES (?, ?, ?, ?, ?)",
                (sid, "user", turn["user"], json.dumps(turn["user_meta"]) if turn["user_meta"] else None, user_ts),
            )

            # Save assistant message
            cur.execute(
                "INSERT INTO messages (session_id, role, content, metadata, created_at) VALUES (?, ?, ?, ?, ?)",
                (sid, "assistant", turn["assistant"], json.dumps(turn["assistant_meta"]), assistant_ts),
            )

            # Log sentiment analysis step
            sentiment = turn["sentiment"]
            sentiment_duration = 850 + (i * 50) + (hash(sid) % 200)  # realistic ~850-1100ms
            cur.execute(
                "INSERT INTO step_logs (session_id, step_name, duration_ms, input_json, output_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (sid, "analyse_sentiment", sentiment_duration,
                 json.dumps({"text": turn["user"]}), json.dumps(sentiment), user_ts),
            )

            # Log retrieve_content step (only when plan exists, simulating tool call)
            if turn["assistant_meta"].get("plan"):
                retrieval_duration = 15 + (hash(sid + str(i)) % 30)  # realistic ~15-45ms
                cur.execute(
                    "INSERT INTO step_logs (session_id, step_name, duration_ms, input_json, output_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (sid, "retrieve_content", retrieval_duration,
                     json.dumps({"themes": sentiment["themes"]}),
                     json.dumps({"items_count": len(turn["assistant_meta"]["plan"]["actions"])}),
                     user_ts),
                )

            # Log companion_reply step
            reply_duration = 2200 + (i * 100) + (hash(sid) % 500)  # realistic ~2200-2700ms
            companion_output = {
                "reply": turn["assistant"],
                "plan": turn["assistant_meta"].get("plan"),
                "tool_called": turn["assistant_meta"].get("plan") is not None,
            }
            cur.execute(
                "INSERT INTO step_logs (session_id, step_name, duration_ms, input_json, output_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (sid, "companion_reply", reply_duration, None, json.dumps(companion_output), assistant_ts),
            )

            # Log guardrails step
            guardrails = turn["assistant_meta"].get("guardrails", {"approved": True, "issues": [], "suggested_fixes": []})
            guardrails_duration = 650 + (hash(sid + str(i)) % 200)  # realistic ~650-850ms
            cur.execute(
                "INSERT INTO step_logs (session_id, step_name, duration_ms, input_json, output_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (sid, "guardrails", guardrails_duration, None, json.dumps(guardrails), assistant_ts),
            )

            # Save checkpoint
            cur.execute(
                "INSERT INTO checkpoints (session_id, step_name, state_json, created_at) VALUES (?, ?, ?, ?)",
                (sid, "post_sentiment", json.dumps({"sentiment": sentiment}), user_ts),
            )
            cur.execute(
                "INSERT INTO checkpoints (session_id, step_name, state_json, created_at) VALUES (?, ?, ?, ?)",
                (sid, "post_companion", json.dumps({"reply": turn["assistant"][:100], "plan": turn["assistant_meta"].get("plan")}), assistant_ts),
            )

            total_turns += 1

    conn.commit()
    conn.close()

    print(f"Seeded {len(all_conversations)} sessions ({len(CHAT_CONVERSATIONS)} chat + {len(VOICE_CONVERSATIONS)} voice) with {total_turns} total turns.")
    print()
    for s in CHAT_SESSIONS:
        print(f"  Chat:  {s['id']:20s} \u2014 {s['label']}")
    for s in VOICE_SESSIONS:
        print(f"  Voice: {s['id']:20s} \u2014 {s['label']}")


if __name__ == "__main__":
    seed_database()
