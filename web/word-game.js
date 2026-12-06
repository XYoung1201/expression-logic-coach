// A cloze round uses the author's examples and the four words from the same scene.
export function mountWordGame(container, terms) {
  if (!container || terms.length < 2) return;
  const panel = document.createElement('details');
  panel.className = 'meaning-game';
  const summary = document.createElement('summary');
  summary.textContent = '辨词快局';
  const body = document.createElement('div');
  body.className = 'meaning-game-body';
  panel.append(summary, body);
  container.replaceChildren(panel);

  let deck = [], previous = -1;
  function next() {
    if (!deck.length) {
      deck = terms.map((_, index) => index);
      for (let i = deck.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [deck[i], deck[j]] = [deck[j], deck[i]];
      }
      if (deck.at(-1) === previous) [deck[0], deck[deck.length-1]] = [deck[deck.length-1], deck[0]];
    }
    const target = deck.pop();
    previous = target;
    const term = terms[target];
    const prompt = document.createElement('p');
    prompt.className = 'meaning-prompt';
    prompt.textContent = '哪一个词最适合填入这句话？';
    const quote = document.createElement('blockquote');
    quote.textContent = term.example.replaceAll(term.word, '＿＿');
    const options = document.createElement('div');
    options.className = 'meaning-options';
    const feedback = document.createElement('p');
    feedback.className = 'meaning-feedback';
    feedback.setAttribute('aria-live', 'polite');
    const again = document.createElement('button');
    again.type = 'button';
    again.className = 'coach-text-button';
    again.textContent = '换一道题 →';
    again.hidden = true;
    again.onclick = () => {next(); body.querySelector('button')?.focus();};
    terms.forEach((choice, index) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = choice.word;
      button.onclick = () => {
        const right = index === target;
        for (const [i, other] of [...options.children].entries()) {
          other.disabled = true;
          other.classList.toggle('meaning-answer', i === target);
        }
        quote.textContent = term.example;
        feedback.textContent = right
          ? '选对了。' + term.word + '指' + term.meaning.replace(/[。.]$/, '') + '。'
          : '本句用「' + term.word + '」。' + term.meaning + '你选的「' + choice.word + '」指' + choice.meaning;
        again.hidden = false;
      };
      options.append(button);
    });
    body.replaceChildren(prompt, quote, options, feedback, again);
  }
  panel.addEventListener('toggle', () => { if (panel.open && !body.childElementCount) next(); });
}
