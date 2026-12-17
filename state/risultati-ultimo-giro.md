# Risultati automatici – ultimo giro

Ora: 17/12/2026 06:50-07:05 (ora italiana). Canale: Make (scenario 9888949), esecuzioni riuscite.

## Candidati (elenco Fightful con anti-cache, data in testa: Thursday, December 17 2026)
- WWE EVOLVE 16.12 (Fightful 17/12 02:41 UTC): PUBBLICATO, ID 387682, https://zonawrestling.net/risultati-wwe-evolve-16-12-2026/
  (immagine 387683, cat. 2+53, tag 354/17223/18904/14255/17663, autore 1). Esecuzione Make 42165417755d4bd0b9eef3b98f68b867.
- DUSK Pro x Pandemonium Pro See You in Vancouver 5.12 (Fightful 16/12 23:35 UTC): PUBBLICATO retrodatato al 06/12 21:00, ID 387685,
  https://zonawrestling.net/risultati-dusk-pro-pandemonium-pro-see-you-in-vancouver-2026/ (immagine 387686, cat. 2+52, autore 1, nessun tag:
  ricerca tag impossibile). Esecuzione Make bd349a4ab52d43a1894c6f18c2fae18e.
- AEW Dynamite 16.12 (Fightful pubblicato 17/12 00:46 UTC, modificato 04:56 UTC): rinviato nel giro automatico, poi PUBBLICATO alle 07:52 su richiesta
  di Giuseppe, ID 387688, https://zonawrestling.net/risultati-aew-dynamite-16-12-2026/ (cat. 2+10805, 8 tag, autore 1, immagine Fightful).
  Esecuzione Make abf27def632a4aaa9deffccf62562f95.
- WWE Worlds Collide: Doomsday 16.12 (Cody Rhodes, Kevin Owens): ESCLUSO, speciale WWE con il main roster (nel dubbio si salta).
- WWE John Cena Classic 14.12: ESCLUSO, speciale WWE del main roster.
- CMLL Martes 15.12, WWE NXT 15.12, MLW Fusion 10.12, GCW Deck The Halls 12.12, WWE Live Brisbane 15.12, CMLL Lunes Clásico 14.12,
  Freelance Thunderbrawl 11.12: già presenti sul sito (giri precedenti).

## ERRORE: password dell'applicazione WordPress del repository
Ogni chiamata wp/v2 tramite GitHub risponde ancora 401 "incorrect_password" (dal 16/12 alle 12:51). Anche la diretta di AEW Dynamite
è fallita: create_post delle 00:46 UTC del 17/12 (results/20261217004619-00-create-post.json) respinto con 401, nessun articolo creato.
Controllo doppioni e verifica fatti con i resoconti precedenti, results/ e le risposte di Make (stato publish, autore 1, immagine, categorie).
Serve aggiornare il segreto WP_APP_PASSWORD del repository.

## Note tecniche
- Clone locale di nuovo in "detached HEAD" e clone superficiale: push respinto con "missing necessary objects". Risolto con
  checkout di main, fetch --unshallow e un unico commit ricreato sopra origin/main.
