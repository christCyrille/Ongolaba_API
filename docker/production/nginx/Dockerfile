FROM nginx:1.21.5-alpine
RUN rm /etc/nginx/conf.d/default.conf
COPY ./default.conf /etc/nginx/conf.d/default.conf
COPY ./fullchain.crt /etc/letsencrypt/live/api.meettogame.com/fullchain.crt
COPY ./privkey.key /etc/letsencrypt/live/api.meettogame.com/privkey.key