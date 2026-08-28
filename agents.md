# Overview

Stage Coach is an app that helps you discover artists similiar to your interests for an upcoming music festival. 
The app examines your artists and musical preferences from spotify, finds similiar artists headlining
at the upcoming music festival, and then generates a sptoify playlist based on your listening interests.


# Implementation

1. Ask the user for a website

First, ask the user for a url that contains the artist for the upcoming music festival. 

Once received, visit the website, and identify all of the artists playing


2. Ask the user to connect their spotify account

Next, ask the user to connect their spotify account so you can see their taste preferences. Connect to the api
and pull a users taste profile with the API (/me/top/artists and /me/top/tracks). 


3. Analyze data and build a playlist
Next, for each festival artists, use spotify's /artists/{id}/related-artists to compute similarity to your top artists, or use audio feature vectors from /audio-features to compare vibe

Lastly, pick the top 100 artists--sorted by affinity score descending. Select 3-5 tracks per artists

Finally, analyze the data, create a playlist, and make that playlist available to the user

Include a mix of followed artists and new artists


# Implementation

Create this as a web app. Write the scripts to fetch data in python
