# WCTD 2026 Hackathon — Team 04

Welcome to your team's official GitHub repository!

## Getting Started

This repository is your team's workspace for the 2026
We Connect The Dots Hackathon.

You will use:
- HTML, CSS, and JavaScript
- Visual Studio Code
- GitHub for collaboration
- WCTD-approved AI tools

## Team Guidelines

- Collaborate with your assigned teammates and mentors.
- Do not upload passwords, API keys, or personal information.
- Keep your project files in this repository.
- Follow your instructors' guidance.

## Your Team Website

Your website address is in the **About** panel at the top right of this page.

1. Change your project and push to `main`.
2. Open the **Actions** tab and wait for **Publish team website** to show a green check. This usually takes a couple of minutes.
3. Open your website.

If the check is red, select the run to read the error. Fix the problem and push again.

**Your website and this repository are public.** Anyone can see your site and read your code, so don't publish personal information, such as home addresses, phone numbers, or private photos, and never commit your `wctd_` AI key or any password.

## Build AI into Your Website

After your first publish, open `/ai-demo.html` on your website and ask it something.

| File | What it does |
|---|---|
| `ai-demo.html` | A page that sends a question to your API. Copy from it for your own pages |
| `api/chat/index.js` | Your API. It adds your team's AI key and calls the WCTD AI service |

To make it your own, start by changing `INSTRUCTIONS` in `api/chat/index.js`, which tells the AI how to behave.

**Your team's AI key** is already in your website's settings, and only your API code can read it, as `process.env.WCTD_AI_KEY`. Don't send it to the browser, print it, or save it in this repository. Your personal `wctd_` VS Code key doesn't belong in your website either.

**Your allowance:**
- Your team has **$10 of AI use**, shared by everyone who visits your site. A simple question costs about $0.001.
- When it runs out, your AI features stop until an administrator adds more. Save some for your demonstration on December 13.
- Your site can make up to 60 AI requests a minute. The key stops working after December 14.

**To test,** push to `main` and try your live website. The key isn't on your computer, so AI features won't work when you run the site locally.

**Using a framework?** Plain HTML publishes without any changes. For React, Vite, or similar, change `output_location` in `.github/workflows/publish-site.yml` to your build folder, usually `dist` or `build`. Ask a mentor if you're unsure.

Let's build something amazing!
