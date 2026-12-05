const contactForm = document.querySelector(".contact-form");
const sendButton = contactForm.querySelector("button");
const feedback = contactForm.querySelector('[role="status"]');

contactForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (sendButton.disabled) return;

  sendButton.disabled = true;
  feedback.textContent = "Sending…";
  try {
    const response = await fetch(contactForm.action, {
      method: "POST",
      body: new URLSearchParams(new FormData(contactForm)),
    });
    const result = await response.json();
    feedback.textContent = result.message;
    if (response.ok) contactForm.reset();
  } catch {
    feedback.textContent = "We could not confirm delivery. Please try again later.";
  } finally {
    sendButton.disabled = false;
  }
});
