# Voiceover Studio (Mac)

Local English + Urdu voiceover tool (Microsoft edge-tts voices + offline Kokoro studio voices). Browser mein chalta hai: http://localhost:7860

## Sab se aasaan tareeqa
**`Voiceover-Studio-Mac.zip`** download karo — is mein poora tool (Dock wali `USA Voiceover.app` ke saath) ready hai. Phir neeche wale steps.

## Setup (Apple Silicon M1–M5)
1. Python install karo: https://www.python.org/downloads/macos/ (.pkg)
2. Zip unzip karo, `USA-Voiceover-Tool` folder ko **Documents** mein rakh do.
3. Terminal mein yeh chalao (Mac ki warning hatane ke liye):
   ```
   xattr -dr com.apple.quarantine ~/Documents/USA-Voiceover-Tool
   chmod +x ~/Documents/USA-Voiceover-Tool/start.command
   ```
4. `start.command` par **right-click → Open → Open**. Pehli dafa 2–5 minute setup (internet chahiye).
5. Browser mein tool khulega. Microsoft voices (English + Urdu Asad/Uzma) foran chalengi; Studio voices (Fenrir, Michael, Heart...) pehli dafa ~350 MB model khud download karengi.
6. Voiceover files `output` folder mein save hoti hain.
