// Served at /static/js/main.js and linked from templates/base.html.
console.log("ClinicQ starter app loaded");

const joinForm = document.getElementById("join-form");
if (joinForm) {
  joinForm.addEventListener("submit", () => {
    const button = joinForm.querySelector("button[type=submit]");
    if (button) {
      button.disabled = true;
      button.textContent = "Getting your ticket…";
    }
  });
}

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
});

const ticketDetailsModal = document.getElementById("ticket-details-modal");
if (ticketDetailsModal) {
  const modal = bootstrap.Modal.getOrCreateInstance(ticketDetailsModal);
  const modalTitle = document.getElementById("ticket-details-title");
  const modalBody = document.getElementById("ticket-details-body");

  const appendDetail = (container, label, value, fallback) => {
    const section = document.createElement("section");
    section.className = "mb-3";

    const heading = document.createElement("h3");
    heading.className = "h6";
    heading.textContent = label;

    const content = document.createElement("p");
    content.className = "mb-0 text-break";
    content.textContent = value || fallback;

    section.append(heading, content);
    container.append(section);
  };

  const showTicketDetails = async (row) => {
    modalTitle.textContent = "Ticket details";
    modalBody.replaceChildren(
      Object.assign(document.createElement("p"), {
        className: "mb-0 text-body-secondary",
        textContent: "Loading ticket details…",
      }),
    );
    modal.show();

    try {
      const response = await fetch(row.dataset.ticketDetailsUrl);
      if (!response.ok) {
        throw new Error(`Ticket details request failed (${response.status}).`);
      }

      const details = await response.json();
      const content = document.createDocumentFragment();
      const contactDetails = [
        details.contact.phone_number
          ? `Phone: ${details.contact.phone_number}`
          : null,
        details.contact.email ? `Email: ${details.contact.email}` : null,
      ].filter(Boolean);

      modalTitle.textContent = `Ticket ${details.ticket_code}`;
      appendDetail(content, "Message", details.description, "No message provided.");
      appendDetail(
        content,
        "Contact details",
        contactDetails.join("\n"),
        "No contact details provided.",
      );

      const photosSection = document.createElement("section");
      photosSection.className = "mb-1";
      const photosHeading = document.createElement("h3");
      photosHeading.className = "h6";
      photosHeading.textContent = "Device photos";
      photosSection.append(photosHeading);

      if (details.photos.length) {
        const photosGrid = document.createElement("div");
        photosGrid.className = "ticket-photo-grid";
        details.photos.forEach((photo, index) => {
          const image = document.createElement("img");
          image.src = photo.url;
          image.alt = `Uploaded device photo ${index + 1} for ticket ${details.ticket_code}`;
          image.className = "img-fluid rounded border";
          photosGrid.append(image);
        });
        photosSection.append(photosGrid);
      } else {
        const noPhotos = document.createElement("p");
        noPhotos.className = "mb-0";
        noPhotos.textContent = "No photos uploaded.";
        photosSection.append(noPhotos);
      }

      content.append(photosSection);
      modalBody.replaceChildren(content);
    } catch (error) {
      console.error("Could not load ticket details.", error);
      const errorMessage = document.createElement("p");
      errorMessage.className = "alert alert-danger mb-0";
      errorMessage.setAttribute("role", "alert");
      errorMessage.textContent = "Ticket details could not be loaded. Please try again.";
      modalBody.replaceChildren(errorMessage);
    }
  };

  document.querySelectorAll(".staff-queue-row").forEach((row) => {
    row.addEventListener("click", (event) => {
      if (event.target.closest("a, button, form, input, select, textarea, label")) return;
      showTicketDetails(row);
    });
    row.addEventListener("keydown", (event) => {
      if (event.target !== row || !["Enter", " "].includes(event.key)) return;
      event.preventDefault();
      showTicketDetails(row);
    });
  });
}
