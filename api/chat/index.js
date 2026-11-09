// Your team's AI API. Your website calls it at /api/chat, and it calls the WCTD
// AI service for you. Change anything here to build your own AI feature or agent.
//
// Your team's AI key is in a site setting called WCTD_AI_KEY. Code here can read it,
// but never send it to the browser, print it, or save it in your repository.

const AI_URL = 'https://ashy-field-0117ace0f.4.azurestaticapps.net/api/v1/chat/completions';
const MODEL = 'wctd-gpt-4.1-mini';
const MAX_MESSAGE_LENGTH = 2000;

// Try changing this first. It tells the AI how to behave on your website.
const INSTRUCTIONS = 'You are a friendly assistant on a student hackathon website. Keep answers short.';

function respond(context, status, body) {
    context.res = { status, headers: { 'Content-Type': 'application/json' }, body };
}

function friendlyError(status, code) {
    if (code === 'team_budget_reached') return 'This team has used its AI allowance.';
    if (status === 401) return 'This team\'s AI key is not working. Ask an administrator.';
    if (status === 429) return 'The AI is busy. Please try again in a minute.';
    return 'The AI could not answer right now.';
}

module.exports = async function (context, req) {
    const message = req.body?.message;
    if (typeof message !== 'string' || !message.trim() || message.length > MAX_MESSAGE_LENGTH) {
        return respond(context, 400, { error: `Send a message of 1 to ${MAX_MESSAGE_LENGTH} characters.` });
    }

    const key = process.env.WCTD_AI_KEY;
    if (!key) {
        return respond(context, 503, { error: 'The AI key has not been set up for this site yet.' });
    }

    try {
        const response = await fetch(AI_URL, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'api-key': key },
            body: JSON.stringify({
                model: MODEL,
                max_tokens: 500,
                messages: [
                    { role: 'system', content: INSTRUCTIONS },
                    { role: 'user', content: message }
                ]
            }),
            signal: AbortSignal.timeout(40000)
        });
        const data = await response.json();

        if (!response.ok) {
            return respond(context, response.status, {
                error: friendlyError(response.status, data.error?.code)
            });
        }
        return respond(context, 200, { reply: data.choices[0].message.content });
    } catch {
        return respond(context, 502, { error: 'The AI could not answer right now.' });
    }
};
