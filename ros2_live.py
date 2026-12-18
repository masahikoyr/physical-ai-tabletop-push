"""Run a live 10 Hz simulation and publish telemetry using ROS 2 Humble (optional)."""
import argparse
import numpy as np
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Point, Vector3
from arm import DT, STEPS, KICK_M, KICK_STEP, advance, basis, scene
from policy import Policy


class PushNode(Node):
    def __init__(self, seed, kick):
        super().__init__('tabletop_push')
        self.policy = Policy()
        self.state = scene(seed)
        self.shift = KICK_M*basis(self.state.puck,self.state.goal)[:,1]
        self.step = 0
        self.kick = kick
        self.publishers_by_name = {
            n:self.create_publisher(t,'/push/'+n,10) for n,t in
            [('observation',Vector3),('command',Vector3),('puck',Point),('goal',Point),('joint_angles',Vector3)]}
        self.timer = self.create_timer(DT,self.tick)

    def send(self,name,kind,values):
        msg=kind()
        msg.x,msg.y,msg.z=map(float,values)
        self.publishers_by_name[name].publish(msg)

    def tick(self):
        s=self.state
        if self.kick and self.step==KICK_STEP:
            s.puck += self.shift
        obs=s.observe()
        vel=self.policy(obs) if self.step<STEPS else np.zeros(2)
        self.send('observation',Vector3,obs)
        self.send('command',Vector3,[*vel,0])
        self.send('puck',Point,[*s.puck,0])
        self.send('goal',Point,[*s.goal,0])
        self.send('joint_angles',Vector3,[*s.q,0])
        if self.step==STEPS:
            self.get_logger().info(f'Final error {obs[2]*1000:.2f} mm')
            self.timer.cancel()
        else:
            advance(s,vel)
        self.step+=1


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',type=int,default=1001)
    parser.add_argument('--kick',action='store_true')
    args,ros_args=parser.parse_known_args()
    rclpy.init(args=ros_args)
    node=PushNode(args.seed,args.kick)
    try:
        while rclpy.ok() and node.step<=STEPS:
            rclpy.spin_once(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
