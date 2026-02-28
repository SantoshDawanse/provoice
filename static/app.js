const MAX_FILE_SIZE = 25 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".mp3", ".wav", ".m4a"];

const form = document.getElementById("translate-form");
const fileInput = document.getElementById("audio-file");
const languageSelect = document.getElementById("target-language");
const submitButton = document.getElementById("submit-btn");
const loading = document.getElementById("loading");
const errorBox = document.getElementById("error");
const resultSection = document.getElementById("result");
const audioPlayer = document.getElementById("audio-player");
const downloadLink = document.getElementById("download-link");

let currentAudioUrl = null;

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearError();
  hideResult();

  const selectedFile = fileInput.files[0];
  const targetLanguage = languageSelect.value;

  if (!selectedFile) {
    showError("Please choose an audio file.");
    return;
  }

  const dotIndex = selectedFile.name.lastIndexOf(".");
  const extension = dotIndex === -1 ? "" : selectedFile.name.slice(dotIndex).toLowerCase();
  if (!ALLOWED_EXTENSIONS.includes(extension)) {
    showError("Unsupported format. Use mp3, wav, or m4a.");
    return;
  }

  if (selectedFile.size > MAX_FILE_SIZE) {
    showError("File too large. Maximum size is 25MB.");
    return;
  }

  setLoading(true);
  try {
    const formData = new FormData();
    formData.append("audio_file", selectedFile);
    formData.append("target_language", targetLanguage);

    const response = await fetch("/translate-audio", {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      let message = "Something went wrong while processing audio.";
      try {
        const payload = await response.json();
        if (payload && payload.detail) {
          message = payload.detail;
        }
      } catch (_e) {
        // Keep default message when response body is not JSON.
      }
      throw new Error(message);
    }

    const outputBlob = await response.blob();
    currentAudioUrl = URL.createObjectURL(outputBlob);
    audioPlayer.src = currentAudioUrl;

    const filename = resolveDownloadName(response) || "translated_audio.mp3";
    downloadLink.href = currentAudioUrl;
    downloadLink.download = filename;

    resultSection.classList.remove("hidden");
  } catch (error) {
    showError(error.message || "Translation failed.");
  } finally {
    setLoading(false);
  }
});

function setLoading(isLoading) {
  submitButton.disabled = isLoading;
  loading.classList.toggle("hidden", !isLoading);
}

function showError(message) {
  errorBox.textContent = message;
  errorBox.classList.remove("hidden");
}

function clearError() {
  errorBox.textContent = "";
  errorBox.classList.add("hidden");
}

function hideResult() {
  resultSection.classList.add("hidden");
  audioPlayer.removeAttribute("src");
  if (currentAudioUrl) {
    URL.revokeObjectURL(currentAudioUrl);
    currentAudioUrl = null;
  }
}

function resolveDownloadName(response) {
  const header = response.headers.get("content-disposition");
  if (!header) {
    return null;
  }

  const utf8Match = header.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8Match?.[1]) {
    return decodeURIComponent(utf8Match[1]);
  }

  const plainMatch = header.match(/filename="?([^"]+)"?/i);
  if (plainMatch?.[1]) {
    return plainMatch[1];
  }

  return null;
}
