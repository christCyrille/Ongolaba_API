#! /bin/bash


git add .

git commit -m "V pour contabo"

if [ -z "144.91.122.214" ]
then
    echo "DIGITAL_OCEAN_IP_ADDRESS not defined"
    exit 0
fi

git archive --format tar --output ./project_meettos_chat.tar master

echo "Uploading the project.....:-)...Be Patient!"
scp ./project_meettos_chat.tar root@144.91.122.214:/tmp/project_meettos_chat.tar
echo "Upload complete....:-)"


echo "Building the image......."
ssh -tt -o StrictHostKeyChecking=no root@144.91.122.214 << 'ENDSSH'

    mkdir -p /app_meettos_chat
    rm -rf /app_meettos_chat/* && tar -xf /tmp/project_meettos_chat.tar -C /app_meettos_chat
    docker-compose -f /app_meettos_chat/production.yml up --build -d --remove-orphans

ENDSSH
echo "Build completed successfully.......:-)"